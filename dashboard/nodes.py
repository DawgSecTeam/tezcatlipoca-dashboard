"""The target catalog: the deploy backends a run may be placed on, as dynamic config.

Two platforms live in one catalog: Proxmox hosts (`platform: proxmox`, the historical
shape — endpoint/node/datastore/token) and GCP targets (`platform: gcp`, project/zone
plus the service-account key, server-side). Tokens and keys live here (0600) and are
injected into a run's process env; the per-run lists handed to the engine carry only
the token_env NAMES, so no secret lands in a worktree, a run record or a node list.

A GCP run needs no nodes.json at all (one zone per range is the engine's gcp model),
so the gcp credential rides as a per-run file the runner materializes, pointed at by
TEZ_GCP_CREDENTIALS_PATH.
"""

import json
import logging
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from dashboard import config

log = logging.getLogger(__name__)

PROXMOX = "proxmox"
GCP = "gcp"
KNOWN = (PROXMOX, GCP)

FIELDS = ("name", "platform", "endpoint", "node", "datastore", "engine_base_vmid",
          "engine_mgmt_ip", "engine_mgmt_gw", "jump_mgmt_ip", "ssh_host", "jump_template",
          "weight", "max_teams", "project", "zone", "tls_fingerprint")
REQUIRED = {"proxmox": ("name", "endpoint", "node", "datastore"),
            "gcp": ("name", "project", "zone")}
_TOKEN_ENV = re.compile(r"[^A-Za-z0-9]+")


def catalog_path():
    return config.data_dir() / "nodes.json"


def token_env_for(name):
    return "TEZ_NODE_TOKEN_" + _TOKEN_ENV.sub("_", name).upper()


def load():
    try:
        data = json.loads(catalog_path().read_text())
    except FileNotFoundError:
        return {"balancing": {}, "nodes": []}
    except ValueError as e:
        raise ValueError(f"node catalog is malformed: {e}") from e
    # Shape-check what parsed: a hand-edited catalog that is a top-level list/scalar, or
    # whose "nodes" is not a list of objects, must fail with a controlled ValueError here
    # rather than an AttributeError from data.get / n.get downstream (finding 218).
    if not isinstance(data, dict):
        raise ValueError("node catalog is malformed: the top level must be a JSON object, "
                         f"got {type(data).__name__}")
    balancing = data.get("balancing")
    if balancing is not None and not isinstance(balancing, dict):
        raise ValueError("node catalog is malformed: 'balancing' must be an object, "
                         f"got {type(balancing).__name__}")
    rows = data.get("nodes")
    if rows is not None:
        if not isinstance(rows, list):
            raise ValueError("node catalog is malformed: 'nodes' must be a list, "
                             f"got {type(rows).__name__}")
        for entry in rows:
            if not isinstance(entry, dict):
                raise ValueError("node catalog is malformed: every node must be an object, "
                                 f"got {type(entry).__name__}")
    return {"balancing": balancing or {}, "nodes": rows or []}


def _endpoint_origin(endpoint):
    """Scheme+authority of a Proxmox endpoint: what a token is scoped to."""
    try:
        parts = urlsplit(str(endpoint or ""))
    except ValueError:
        return str(endpoint or "")
    return parts.scheme.lower(), parts.netloc.lower()


def save(nodes, balancing, confirm_token_reuse=False):
    # The UI round-trips a masked catalog: an entry with no token keeps the stored one.
    old = {n["name"]: {"token": n.get("token"), "credentials": n.get("credentials"),
                       "endpoint": n.get("endpoint")} for n in load()["nodes"]}
    clean, seen = [], set()
    for raw in nodes:
        platform = str(raw.get("platform") or PROXMOX)
        if platform not in KNOWN:
            raise ValueError(f"node {raw.get('name') or '?'} has unknown platform {platform!r} "
                             f"(known: {', '.join(KNOWN)})")
        node = {k: v for k, v in raw.items() if k in FIELDS or k in ("token", "credentials")}
        node["platform"] = platform
        for key in REQUIRED[platform]:
            if not str(node.get(key) or "").strip():
                raise ValueError(f"node {node.get('name') or '?'} is missing '{key}'")
        if node["name"] in seen:
            raise ValueError(f"duplicate node name {node['name']!r}")
        seen.add(node["name"])
        secret_key = "credentials" if platform == GCP else "token"
        previous = old.get(node["name"]) or {}
        if not node.get(secret_key):
            # The masked round-trip keeps the stored secret ONLY while the target is the same.
            # Re-using it after an endpoint edit sent the estate token to whatever host the
            # editor named (the token is injected into every run's env), so a changed target
            # needs the secret supplied for that target, or an explicit reuse confirmation.
            changed = previous.get(secret_key) and \
                _endpoint_origin(previous.get("endpoint")) != _endpoint_origin(node.get("endpoint"))
            if changed and not confirm_token_reuse:
                raise ValueError(
                    f"node {node['name']!r} changed its endpoint "
                    f"({previous.get('endpoint')!r} -> {node.get('endpoint')!r}); supply its "
                    f"token for the new host, or pass confirm_token_reuse to keep the stored "
                    f"one deliberately")
            if changed:
                log.warning("node %r changed its endpoint to %r with confirm_token_reuse: "
                            "keeping the token stored for the previous host",
                            node["name"], node.get("endpoint"))
            node[secret_key] = previous.get(secret_key) or ""
        clean.append(node)
    path = catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"balancing": balancing or {}, "nodes": clean}, indent=2))
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    return {"balancing": balancing or {}, "nodes": clean}


def view(catalog):
    out = []
    for n in catalog["nodes"]:
        row = {k: n.get(k) for k in FIELDS}
        row["platform"] = n.get("platform") or PROXMOX
        row["has_token"] = bool(n.get("token"))
        row["has_credentials"] = bool(n.get("credentials"))
        out.append(row)
    return {"balancing": catalog["balancing"], "nodes": out}


def token_env(catalog):
    # Every catalog token goes into every run's env, so a later verify/destroy resolves
    # its placement's token_env without the list being re-sent.
    return {token_env_for(n["name"]): n["token"] for n in catalog["nodes"]
            if (n.get("platform") or PROXMOX) == PROXMOX and n.get("token")}


def gcp_entry(catalog=None):
    """The catalog's gcp target (one per estate today; the name-select comes later)."""
    catalog = catalog if catalog is not None else load()
    for n in catalog.get("nodes") or []:
        if (n.get("platform") or PROXMOX) == GCP:
            return n
    return None


def run_list(catalog, names):
    # The selected subset, in the engine's nodes.json schema — token_env names only.
    by_name = {n["name"]: n for n in catalog["nodes"]}
    missing = [x for x in names if x not in by_name]
    if missing:
        raise ValueError(f"unknown node(s): {', '.join(missing)}")
    gcp = [x for x in names if (by_name[x].get("platform") or PROXMOX) == GCP]
    if gcp:
        # the engine's nodes.json is the Proxmox placement schema: a gcp run gets no
        # node list at all (one zone per range), so a mixed selection can't be honored.
        raise ValueError(f"gcp target(s) take no node list: {', '.join(gcp)}")
    no_token = [x for x in names if not by_name[x].get("token")]
    if no_token:
        raise ValueError(f"node(s) without an API token: {', '.join(no_token)}")
    return {"balancing": catalog["balancing"],
            "nodes": [{**{k: by_name[x].get(k) for k in FIELDS},
                       "platform": PROXMOX,
                       "token_env": token_env_for(x)} for x in names]}


# ---- node health (F-072: a dead estate must be visible, not inferred from a stale catalog) ----

HEALTH_TTL = 30          # seconds between the service's background probes
_PROBE_TIMEOUT = 3       # seconds per endpoint; the health loop must not pile up
_health = {}             # node name -> {ok, checked_at, last_ok, last_error}
_health_lock = threading.Lock()


_PROBE_TLS = ssl.create_default_context()
_PROBE_TLS.check_hostname = False
_PROBE_TLS.verify_mode = ssl.CERT_NONE


def _probe(node):
    """One reachability read of a Proxmox endpoint: is the API answering, or why not.

    The probe deliberately sends NO token and does not verify the certificate (Proxmox ships
    self-signed by default): it answers "is the host alive", and a background loop must not
    paint a stored estate token across the network. Any HTTP status counts as alive."""
    url = str(node.get("endpoint") or "").rstrip("/") + "/api2/json/version"
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=_PROBE_TIMEOUT,
                                    context=_PROBE_TLS) as resp:
            resp.read(1)
        return True, ""
    except urllib.error.HTTPError as e:  # a 401/403 still proves the listener is up
        e.close()
        return True, ""
    except Exception as e:  # DNS, refused, timeout, ... — one availability fact
        return False, f"{type(e).__name__}: {e}"


def health(catalog=None, refresh=False):
    """Last-ok/last-error per Proxmox node; probes now only when `refresh` is set.

    The service probes on a timer and GET /api/nodes reads the recorded result, so a page
    load never blocks on an unreachable estate; `?refresh=1` asks for a live check."""
    if refresh:
        catalog = catalog if catalog is not None else load()
        now = time.time()
        rows = {}
        for n in catalog.get("nodes") or []:
            if (n.get("platform") or PROXMOX) != PROXMOX or not n.get("endpoint"):
                continue
            ok, error = _probe(n)
            previous = _health.get(n["name"]) or {}
            rows[n["name"]] = {
                "ok": ok,
                "checked_at": now,
                "last_ok": now if ok else previous.get("last_ok"),
                "last_error": "" if ok else error,
            }
        with _health_lock:
            _health.clear()
            _health.update(rows)
    with _health_lock:
        return {name: dict(row) for name, row in _health.items()}

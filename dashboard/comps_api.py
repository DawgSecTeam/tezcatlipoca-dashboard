"""Competition CRUD API — ported from tezcatlipoca's webui/server.py.

Edits the ONE canonical home of a competition in the competitions checkout (Compfile,
boxes.json, box_services.json, box_vulns.json, injects/, packet.md) and reads nakon's
catalog for the "add config" pickers. Runs (deploy/verify/destroy/scrim) are the run
queue's job (see app.py / runner.py); this module only owns definitions."""

import json
import logging
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, FastAPI, HTTPException
from pydantic import BaseModel

from dashboard import config, estate, nodes

log = logging.getLogger(__name__)

COMPS = config.competitions_checkout()
NAKON_DIR = config.nakon_dir()

sys.path.insert(0, str(config.engine_checkout()))  # engine modules the routes call into
sys.path.insert(0, str(NAKON_DIR))

try:  # nakon's catalog reads its own .env; never overrides an exported value
    from dotenv import load_dotenv
    load_dotenv(NAKON_DIR / ".env")
except ImportError:
    pass

# F-61: create_app() extends THIS app's router.routes into the main app — default docs
# routes included — so the schema stayed reachable anonymously even with the main app's
# docs disabled. Disable them here too; only the API routes should be copied over.
app = FastAPI(title="tezcatlipoca-dashboard", docs_url=None, redoc_url=None,
              openapi_url=None)

COMP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
BOX_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")


# ── helpers ─────────────────────────────────────────────────────────────────────────────

def comps_root() -> Path:
    return COMPS.resolve()


def contained(root: Path, name: str) -> Path:
    """`name` resolved under `root`, refusing absolute paths, `..` and symlink escapes.

    Every file a route derives from request/definition input goes through here: the comp
    dir must stay under the competitions root, and an inject's `description_file` under its
    inject dir (an absolute path or `../` used to read/write anywhere as the service user)."""
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(400, "a relative file name is required")
    parts = Path(name)
    if parts.is_absolute():
        raise HTTPException(400, f"{name!r} must be relative to {root.name}/")
    if ".." in parts.parts:
        raise HTTPException(400, f"{name!r} escapes {root.name}/")
    root = root.resolve()
    target = (root / name).resolve()
    if target == root or not target.is_relative_to(root):
        raise HTTPException(400, f"{name!r} escapes {root.name}/")
    return target


def comp_dir(comp_id: str) -> Path:
    if not COMP_ID_RE.match(comp_id):
        raise HTTPException(400, f"invalid competition id {comp_id!r}")
    root = comps_root()
    d = contained(root, comp_id)
    if d == root or not d.is_dir():
        raise HTTPException(404, f"no competition {comp_id!r}")
    return d


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        # ValueError covers a malformed file (JSONDecodeError subclasses it). Letting it
        # escape turned one bad boxes.json into a 500 on every endpoint that reads it.
        return default


def write_json(path: Path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def read_compfile(path: Path) -> list:
# Compfile is `key value` lines (utils.load_compfile). Keep order + unknown keys.
    items = []
    try:
        for line in path.read_text().splitlines():
            s = line.strip()
            if not s:
                continue
            key, _, value = s.partition(" ")
            items.append([key, value.strip()])
    except FileNotFoundError:
        pass
    return items


def write_compfile(path: Path, items: list):
    lines = []
    for key, value in items:
        key = str(key).strip()
        value = " ".join(str(value).split())  # one line per key, no embedded newlines
        if key and " " not in key:
            lines.append(f"{key} {value}".rstrip())
    path.write_text("\n".join(lines) + "\n")


def pin_name(pin) -> str:
    return pin if isinstance(pin, str) else pin.get("name", "")


def os_to_platform(template: str) -> str:
    # Same rule nakon_config_ops.os_to_platform uses; duplicated so the UI imports nothing heavy.
    return "windows" if "win" in (template or "").lower() else "linux"


def list_injects(d: Path) -> list:
    out = []
    root = d / "injects"
    if not root.is_dir():
        return out
    for p in sorted(root.iterdir()):
        meta = read_json(p / "inject.json", None) if p.is_dir() else None
        if meta is None:
            continue
        out.append({"slug": p.name, **{k: meta.get(k) for k in (
            "title", "open_offset_min", "due_offset_min", "close_offset_min")}})
    return out


def comp_summary(d: Path) -> dict:
    cf = dict(read_compfile(d / "Compfile"))
    boxes = read_json(d / "boxes.json", [])
    services = read_json(d / "box_services.json", {})
    vulns = read_json(d / "box_vulns.json", {})
    return {
        "id": d.name,
        "name": cf.get("name") or d.name,
        "scenario": cf.get("scenario", ""),
        "difficulty": cf.get("difficulty", ""),
        "boxes": len(boxes),
        "injects": len(list_injects(d)),
        "services": sum(len(v) for v in services.values()),
        "misconfigs": sum(len(v) for v in vulns.values()),
        "modified": max((p.stat().st_mtime for p in d.iterdir()), default=0),
    }


# ── competitions ────────────────────────────────────────────────────────────────────────

@app.get("/api/comps")
def list_comps():
    # A fresh install has no competitions checkout: the runner clones it on the FIRST run, so
    # before that every read here would raise FileNotFoundError and the SPA would show a bare
    # "internal server error" with no hint (2026-11-06 audit). Name the missing path instead —
    # 503 with an actionable detail, and let /api/health report the same dependency.
    if not COMPS.is_dir():
        raise HTTPException(
            503,
            f"competitions checkout is missing: {COMPS} does not exist. "
            f"Clone {config.competitions_repo_url()} there, or submit any run — the runner "
            f"clones it on first use.",
        )
    out = []
    for d in sorted(COMPS.iterdir()):
        if d.is_dir() and (d / "Compfile").exists():
            out.append(comp_summary(d))
    return out


class NewComp(BaseModel):
    id: str
    name: str
    scenario: str = ""
    difficulty: int = 5


@app.post("/api/comps")
def create_comp(body: NewComp):
    if not COMP_ID_RE.match(body.id):
        raise HTTPException(400, "id may use letters, digits, '.', '_' and '-'")
    d = comps_root() / body.id
    if d.exists():
        raise HTTPException(409, f"competition {body.id!r} already exists")
    d.mkdir(parents=True)
    write_compfile(d / "Compfile", [["name", body.name], ["scenario", body.scenario],
                                    ["difficulty", str(body.difficulty)]])
    write_json(d / "boxes.json", [])
    write_json(d / "box_services.json", {})
    write_json(d / "box_vulns.json", {})
    (d / "injects").mkdir()
    (d / "packet.md").write_text(f"# {body.name} — Competitor Packet\n")
    return comp_summary(d)


@app.get("/api/comps/{comp_id}")
def get_comp(comp_id: str):
    d = comp_dir(comp_id)
    return {
        **comp_summary(d),
        "compfile": read_compfile(d / "Compfile"),
        "boxes": read_json(d / "boxes.json", []),
        "box_services": read_json(d / "box_services.json", {}),
        "box_vulns": read_json(d / "box_vulns.json", {}),
        "injectList": list_injects(d),
        "deployed": estate.has_state(d),
    }


class CompfileBody(BaseModel):
    items: list


@app.put("/api/comps/{comp_id}/compfile")
def put_compfile(comp_id: str, body: CompfileBody):
    d = comp_dir(comp_id)
    # The Compfile's `name` is what every list, breadcrumb and run record shows; without it the
    # competition silently falls back to the directory id. Refuse rather than write a nameless
    # definition (2026-11-06 audit: an empty name saved with no error and no toast).
    if not any(k == "name" and str(v).strip() for k, v in body.items):
        raise HTTPException(400, "the Compfile needs a non-empty 'name'")
    write_compfile(d / "Compfile", body.items)
    return read_compfile(d / "Compfile")


# ── boxes ───────────────────────────────────────────────────────────────────────────────

BOX_FIELDS = ("name", "last_octet", "cpu", "memory_mb", "disk_gb", "disk_iface", "template",
              "unmanaged", "in_path")


def clean_box(raw: dict) -> dict:
    box = {k: raw[k] for k in BOX_FIELDS if k in raw and raw[k] not in ("", None)}
    if "disk_gb" in raw and raw["disk_gb"] is None:
        box["disk_gb"] = None  # null = template disk size; keep it explicit
    if not BOX_RE.match(str(box.get("name", ""))):
        raise HTTPException(400, "box name must be lowercase letters, digits and '-'")
    try:
        octet = int(box.get("last_octet", 0))
    except (TypeError, ValueError):
        raise HTTPException(400, "last_octet must be a number")
    if not 2 <= octet <= 254 and not (octet == 1 and box.get("unmanaged")):
        raise HTTPException(400, "last_octet must be 2–254; .1 is the team gateway — only an "
                                 "unmanaged firewall (in_path or a packet stand-in) sits there")
    box["last_octet"] = octet
    if not box.get("template"):
        raise HTTPException(400, "template (operating system) is required")
    if box.get("in_path"):
        # The in-path firewall is the team's gateway: unmanaged by definition, and its
        # LAN address IS the gateway address the hosts point at.
        if not box.get("unmanaged"):
            raise HTTPException(400, "an in_path firewall is unmanaged by definition — "
                                     "it can take no services, misconfigs or nakon work")
        if octet != 1:
            raise HTTPException(400, "an in_path firewall owns the team gateway address — "
                                     "set last_octet to 1")
    for k in ("cpu", "memory_mb", "disk_gb"):
        if box.get(k) is not None:
            box[k] = int(box[k])
    box.setdefault("cpu", 1)
    box.setdefault("memory_mb", 2048)
    return box


def check_unique(boxes: list, box: dict, skip: Optional[str]):
    for b in boxes:
        if b["name"] == skip:
            continue
        if b["name"] == box["name"]:
            raise HTTPException(409, f"a box named {box['name']!r} already exists")
        if b["last_octet"] == box["last_octet"]:
            raise HTTPException(409, f".{box['last_octet']} is already used by {b['name']}")
    if box.get("in_path") and any(b.get("in_path") for b in boxes if b["name"] != skip):
        raise HTTPException(409, "this lineup already has an in-path firewall — one per "
                                 "competition (every team routes through a single gateway)")


@app.post("/api/comps/{comp_id}/boxes")
def add_box(comp_id: str, raw: dict = Body(...)):
    d = comp_dir(comp_id)
    boxes = read_json(d / "boxes.json", [])
    box = clean_box(raw)
    check_unique(boxes, box, None)
    boxes.append(box)
    write_json(d / "boxes.json", boxes)
    for f in ("box_services.json", "box_vulns.json"):
        m = read_json(d / f, {})
        m.setdefault(box["name"], [])
        write_json(d / f, m)
    return box


@app.put("/api/comps/{comp_id}/boxes/{name}")
def update_box(comp_id: str, name: str, raw: dict = Body(...)):
    d = comp_dir(comp_id)
    boxes = read_json(d / "boxes.json", [])
    idx = next((i for i, b in enumerate(boxes) if b["name"] == name), None)
    if idx is None:
        raise HTTPException(404, f"no box {name!r}")
    box = clean_box({**boxes[idx], **raw})
    if "disk_iface" in raw and not raw["disk_iface"]:
        box.pop("disk_iface", None)
    if "unmanaged" in raw and not raw["unmanaged"]:
        box.pop("unmanaged", None)
    if "in_path" in raw and not raw["in_path"]:
        box.pop("in_path", None)  # dropping in_path must also drop unmanaged if raw asked
    check_unique(boxes, box, name)
    boxes[idx] = box
    write_json(d / "boxes.json", boxes)
    if box["name"] != name:  # carry this box's pins across a rename
        for f in ("box_services.json", "box_vulns.json"):
            m = read_json(d / f, {})
            m = {(box["name"] if k == name else k): v for k, v in m.items()}
            write_json(d / f, m)
    return box


@app.delete("/api/comps/{comp_id}/boxes/{name}")
def delete_box(comp_id: str, name: str):
    d = comp_dir(comp_id)
    boxes = read_json(d / "boxes.json", [])
    if not any(b["name"] == name for b in boxes):
        raise HTTPException(404, f"no box {name!r}")
    write_json(d / "boxes.json", [b for b in boxes if b["name"] != name])
    for f in ("box_services.json", "box_vulns.json"):
        m = read_json(d / f, {})
        m.pop(name, None)
        write_json(d / f, m)
    return {"ok": True}


def normalize_pin(pin):
# Write back in the file's own idiom: a bare name when there is nothing but a name.
    if isinstance(pin, str):
        return pin
    if not isinstance(pin, dict) or not pin.get("name"):
        raise HTTPException(400, "each entry needs a name")
    out = {k: v for k, v in pin.items() if v not in (None, "", {}, False)}
    if "port" in out:
        out["port"] = int(out["port"])
    if isinstance(out.get("vars"), dict):
        out["vars"] = {str(k): str(v) for k, v in out["vars"].items() if str(k).strip()}
        if not out["vars"]:
            out.pop("vars")
    return out["name"] if list(out) == ["name"] else out


@app.put("/api/comps/{comp_id}/boxes/{name}/{kind}")
def put_pins(comp_id: str, name: str, kind: str, pins: list = Body(...)):
    files = {"services": "box_services.json", "misconfigs": "box_vulns.json"}
    if kind not in files:
        raise HTTPException(404)
    d = comp_dir(comp_id)
    box = next((b for b in read_json(d / "boxes.json", []) if b["name"] == name), None)
    if box is None:
        raise HTTPException(404, f"no box {name!r}")
    if box.get("unmanaged"):
        # Reject here, not just at packet-compile: nothing can ever be planted on or
        # scored against an unmanaged box, so accepting the pins would only move the
        # failure to deploy time.
        raise HTTPException(400, f"{name!r} is unmanaged — no services or misconfigs can "
                                 "be planted on or scored against it")
    m = read_json(d / files[kind], {})
    m[name] = [normalize_pin(p) for p in pins]
    write_json(d / files[kind], m)
    return m[name]


# ── injects + packet (markdown) ─────────────────────────────────────────────────────────

def inject_path(d: Path, slug: str) -> Path:
    if not SLUG_RE.match(slug):
        raise HTTPException(400, f"invalid inject slug {slug!r}")
    return contained(d / "injects", slug)


@app.get("/api/comps/{comp_id}/injects/{slug}")
def get_inject(comp_id: str, slug: str):
    p = inject_path(comp_dir(comp_id), slug)
    meta = read_json(p / "inject.json", None)
    if meta is None:
        raise HTTPException(404, f"no inject {slug!r}")
    body_file = meta.get("description_file")
    if body_file:
        target = contained(p, body_file)
        body = target.read_text() if target.is_file() else meta.get("description", "")
    else:
        body = meta.get("description", "")
    return {"slug": slug, "meta": meta, "body": body}


class InjectBody(BaseModel):
    meta: dict
    body: str


@app.put("/api/comps/{comp_id}/injects/{slug}")
def put_inject(comp_id: str, slug: str, data: InjectBody):
    p = inject_path(comp_dir(comp_id), slug)
    p.mkdir(parents=True, exist_ok=True)
    meta = dict(data.meta)
    for k in ("open_offset_min", "due_offset_min", "close_offset_min"):
        if meta.get(k) not in (None, ""):
            meta[k] = int(meta[k])
    o, du, c = (meta.get(k) for k in ("open_offset_min", "due_offset_min", "close_offset_min"))
    if None not in (o, du, c) and not o <= du <= c:
        raise HTTPException(400, "offsets must satisfy open ≤ due ≤ close")
    meta.pop("description", None)
    meta["description_file"] = meta.get("description_file") or "briefing.md"
    target = contained(p, meta["description_file"])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(data.body)
    write_json(p / "inject.json", meta)
    return get_inject(comp_id, slug)


@app.delete("/api/comps/{comp_id}/injects/{slug}")
def delete_inject(comp_id: str, slug: str):
    p = inject_path(comp_dir(comp_id), slug)
    if not (p / "inject.json").exists():
        raise HTTPException(404, f"no inject {slug!r}")
    shutil.rmtree(p)
    return {"ok": True}


@app.get("/api/comps/{comp_id}/packet")
def get_packet(comp_id: str):
    p = comp_dir(comp_id) / "packet.md"
    return {"body": p.read_text() if p.exists() else ""}


class TextBody(BaseModel):
    body: str


@app.put("/api/comps/{comp_id}/packet")
def put_packet(comp_id: str, data: TextBody):
    (comp_dir(comp_id) / "packet.md").write_text(data.body)
    return {"ok": True}


# ── catalog (nakon / vulndb) ────────────────────────────────────────────────────────────

_catalog_cache: dict = {"rows": None, "at": 0.0, "error": None}
_catalog_lock = threading.Lock()
CATALOG_TTL = 300


def _open_source():
# TEZ_WEBUI_CATALOG_FILE (a JSON array of rows) is an offline stand-in for development;
#     otherwise nakon's own `auto` source: vulndb-ui over HTTP if VULNDB_UI_URL, else MySQL.
    fixture = os.getenv("TEZ_WEBUI_CATALOG_FILE")
    if fixture:
        from nakon.catalog.source import DictCatalog
        return DictCatalog(json.loads(Path(fixture).read_text()))
    from nakon.catalog.query import open_source
    return open_source("auto")


def catalog_rows(refresh=False) -> list:
    with _catalog_lock:
        fresh = time.time() - _catalog_cache["at"] < CATALOG_TTL
        if _catalog_cache["rows"] is not None and fresh and not refresh:
            return _catalog_cache["rows"]
        try:
            from nakon.catalog.query import list_configurations
            source = _open_source()
            try:
                rows = list_configurations(source)
            finally:
                getattr(source, "close", lambda: None)()
        except Exception as e:  # unreachable vulndb is an expected state, not a crash
            raise HTTPException(503, f"catalog unavailable: {e}. Set VULNDB_UI_URL (or the "
                                     "MySQL creds) in vendor/nakon/.env.")
        _catalog_cache.update(rows=rows, at=time.time())
        return rows


@app.get("/api/catalog")
def get_catalog(platform: Optional[str] = None, kind: Optional[str] = None,
                search: str = "", refresh: bool = False):
# kind=services → category 'service'; kind=misconfigs → everything else.
    # F-53: catalog_rows() runs FIRST (it 503s with an actionable message when the catalog
    # source is unreachable) and the engine-constants import is guarded — it used to be the
    # first statement, so a missing engine checkout escaped as an unhandled 500 here while
    # the entry route below answered 503 for the same condition.
    rows = catalog_rows(refresh)
    try:
        from common.constants import KNOWN_BROKEN_CONFIGS, REQUIRED_VARS
    except ImportError as e:
        raise HTTPException(503, f"catalog unavailable: the engine checkout is missing or "
                                 f"broken ({e}).") from None
    needle = search.lower().strip()
    out = []
    for row in rows:
        if platform and row["platform"] not in (platform, "other"):
            continue
        if kind == "services" and row["category"] != "service":
            continue
        if kind == "misconfigs" and row["category"] == "service":
            continue
        if needle and needle not in f"{row['name']} {row.get('description') or ''}".lower():
            continue
        out.append({
            **{k: row[k] for k in ("id", "name", "description", "platform", "category",
                                    "type", "run_as", "depends_on")},
            "required_vars": sorted(set(row.get("required_vars") or [])
                                    | set(REQUIRED_VARS.get(row["name"], {}))),
            "identity_vars": [v for v, src in REQUIRED_VARS.get(row["name"], {}).items()
                              if src != "literal"],
            "broken": KNOWN_BROKEN_CONFIGS.get(row["name"]),
        })
    return out


@app.get("/api/catalog/{name}")
def get_catalog_entry(name: str):
    row = next((r for r in catalog_rows() if r["name"] == name), None)
    if row is None:
        raise HTTPException(404, f"{name!r} is not in the catalog")
    # F-53: same guard as get_catalog — both routes answer 503 (not 500) when the engine
    # modules are unavailable, even if the catalog source itself still answers.
    try:
        from common.constants import KNOWN_BROKEN_CONFIGS, REQUIRED_VARS
    except ImportError as e:
        raise HTTPException(503, f"catalog unavailable: the engine checkout is missing or "
                                 f"broken ({e}).") from None
    return {**row,
            "required_vars": sorted(set(row.get("required_vars") or [])
                                    | set(REQUIRED_VARS.get(name, {}))),
            "identity_vars": [v for v, src in REQUIRED_VARS.get(name, {}).items()
                              if src != "literal"],
            "broken": KNOWN_BROKEN_CONFIGS.get(name)}


# ── templates (operating systems) + nodes ───────────────────────────────────────────────

@app.get("/api/templates")
def get_templates():
# Live Proxmox templates when the API is reachable, plus every template any comp already
#     uses (so the picker works offline). Deploy preflight is the real resolver either way.
    used = set()
    for f in COMPS.glob("*/boxes.json"):
        try:
            used.update(b.get("template") for b in json.loads(f.read_text()) if b.get("template"))
        except (ValueError, AttributeError):
            continue
    live = []
    if os.getenv("TEZ_PROXMOX_ENDPOINT") and os.getenv("TEZ_PROXMOX_API_TOKEN"):
        try:
            from config.config_prompts import list_proxmox_templates
            live = list_proxmox_templates()
        except Exception as e:  # noqa: BLE001
            # Never silently: "0 of 17 live" is indistinguishable from an unreachable
            # Proxmox, and this read failed on every call for a day (2026-10-15).
            log.warning("cannot read live templates from Proxmox: %s", e)
            live = []
    names = sorted(set(live) | used)
    return [{"name": n, "platform": os_to_platform(n), "live": n in live} for n in names]


@app.get("/api/nodes")
def get_nodes(refresh: bool = False):
    # Health is the last probe's recorded result; `?refresh=1` also probes now (the service
    # itself probes periodically, so a GET is not normally a network call).
    return {**nodes.view(nodes.load()), "health": nodes.health(refresh=refresh)}


@app.put("/api/nodes")
def put_nodes(body: dict = Body(...)):
    try:
        nodes.save(body.get("nodes") or [], body.get("balancing") or {},
                   confirm_token_reuse=bool(body.get("confirm_token_reuse")))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return nodes.view(nodes.load())

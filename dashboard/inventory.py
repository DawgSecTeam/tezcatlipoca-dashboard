"""The range's deployed infrastructure, projected for the run page's Teams/Infra tabs.

A range's state is the competition's monolithic estate document (`estate-state.json`): every
VM and bridge the deploy created is a record in its `resources` list, its
identity/templates/run sections carry the deploy facts, and `teams.json` (engine-written)
carries the team roster. This projects that document through `dashboard.estate` — the
service-side mirror of the engine's `estate.state`.

The document holds every generated password (its `secrets` section), so everything here reads
named fields and never returns a whole file. A missing workspace, state, document or config
degrades to empty sections instead of a 500.
"""

import json
from pathlib import Path

import yaml
from fastapi import HTTPException

from dashboard import comps_api, estate, ranges

_BRIDGE_KIND = "bridge"

def build_inventory(store, run, rng=None):
    """Project local inventory; an already-resolved range avoids rebuilding the ledger."""
    key = rng["key"] if rng is not None else ranges.range_key(run)
    ws = Path(key)
    if rng is None:
        rng = next((r for r in ranges.build_ranges(store) if r["key"] == key), None)
    state = estate.load_flat(ws)
    document = estate.document(ws)
    boxes = _snapshot_boxes(ws, document, run["comp_id"])
    resources = estate.resources(ws)
    identifiers = _team_identifiers(ws, state)
    platform = state.get("platform") or "proxmox"
    teams = _teams_from_resources(resources, identifiers, _targets(state), boxes, platform)
    networks = _networks_from_resources(resources, identifiers, state, platform)
    machines = _machines_from_resources(resources, state, teams, ws, document, platform)
    return {
        "platform": platform,
        "range": {k: v for k, v in (rng or {"key": key}).items() if k != "runs"},
        "workspace_missing": bool((rng or {}).get("workspace_missing", not ws.is_dir())),
        "deploy": {
            "last_phase": state.get("last_phase"),
            "endpoint": state.get("deployed_endpoint"),
            "seeded": state.get("seeded"),
            "multi_node": state.get("multi_node"),
            "degradations": state.get("degradations") or [],
        },
        "teams": teams,
        "networks": networks,
        "machines": machines,
        "teardown": _teardown(document),
        "counts": {"teams": len(teams), "boxes": sum(len(t["boxes"]) for t in teams),
                   "networks": len(networks)},
    }

def _json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default

def _snapshot_boxes(ws, document, comp_id):
    """Frozen deploy roster, then workspace snapshot, never today's edited definition first."""
    roster = document.get("roster")
    boxes = roster.get("boxes") if isinstance(roster, dict) else None
    if isinstance(boxes, list):
        return [box for box in boxes if isinstance(box, dict)]
    boxes = _json(ws / "boxes.json", None)
    if isinstance(boxes, list):
        return [box for box in boxes if isinstance(box, dict)]
    return _comp_boxes(comp_id)

def _comp_boxes(comp_id):
    """Fallback when the range has no snapshot of its box definitions."""
    try:
        boxes = comps_api.read_json(comps_api.comp_dir(comp_id) / "boxes.json", [])
        return [box for box in boxes if isinstance(box, dict)] if isinstance(boxes, list) else []
    except (HTTPException, OSError, ValueError):
        return []

def _team_identifiers(ws, state):
    """team key -> subnet identifier.

    The document's own roster — `secrets.teams`, which every deploy writes (`ctx.state
    ["teams"]` is absorbed on the first checkpoint) — or the engine-written `teams.json`,
    which a team removal rewrites. Both carry the team's password too, so only `identifier`
    is ever read. With neither (a document from a partial deploy) there is no key to hang a
    subnet on, and the teams list stays empty rather than inventing one.
    """
    for source in (state.get("teams"), _json(ws / "teams.json", {})):
        if not isinstance(source, dict):
            continue
        found = {str(key): str(entry["identifier"])
                 for key, entry in source.items()
                 if isinstance(entry, dict) and entry.get("identifier") not in (None, "")}
        if found:
            return found
    return {}

def _targets(state):
    """vm_name -> the deploy's frozen target row, for a box's assigned address.

    The document's `roster.targets`, written by common/targets.persist_targets at deploy. A
    partial deploy has none, so the caller falls back to the engine's own IP rule.
    """
    rows = state.get("targets")
    return rows if isinstance(rows, dict) else {}

def _teams_from_resources(resources, identifiers, targets, boxes, platform="proxmox"):
    """The recorded team boxes, grouped into the teams the roster names.

    A team box's recorded name is the deploy's vm_name (`team1-web01`, `113-web01` for
    every other team — the engine's positional naming), so the prefix before the first '-'
    is the team key for team1 and the subnet identifier otherwise.
    """
    by_identifier = {v: k for k, v in identifiers.items()}
    last_octet = {b["name"]: b.get("last_octet") for b in boxes if b.get("name")}
    gateway = "2" if platform == "gcp" else "1"
    teams = {k: {"key": k, "identifier": v, "subnet": f"192.168.{v}.0/24",
                 "engine_ip": f"192.168.{v}.{gateway}", "boxes": []}
             for k, v in identifiers.items() if v}
    for row in resources:
        if row.get("kind") != "team_box":
            continue
        prefix, _, box_name = str(row.get("name") or "").partition("-")
        team_key = prefix if prefix in teams else by_identifier.get(prefix)
        if team_key not in teams or not box_name:
            continue
        target = targets.get(row.get("name")) or {}
        ip = target.get("ip") or _fallback_ip(teams[team_key]["identifier"],
                                             last_octet.get(box_name))
        teams[team_key]["boxes"].append({
            "name": box_name,
            "vmid": row.get("vmid"),
            "ip": ip,
            "node": row.get("node") or target.get("node"),
            "started": None,
            "tags": row.get("tags") or [],
        })
    return [teams[k] for k in sorted(teams, key=_team_order)]

def _networks_from_resources(resources, identifiers, state, platform="proxmox"):
    if platform == "gcp":
        return _gcp_networks(resources, identifiers)
    by_identifier = {v: k for k, v in identifiers.items()}
    engine_node = state.get("node") or ""
    out = []
    for row in resources:
        if row.get("kind") != _BRIDGE_KIND:
            continue
        name = str(row.get("bridge") or row.get("name") or "")
        if not name:
            continue
        node = row.get("node") or None
        identifier = name[4:].lstrip("W") if name.startswith("vmbr") else ""
        out.append({
            "name": name,
            "node": node,
            "kind": ("red" if name.startswith("vmbrR")
                     else "transit" if name.startswith("vmbrW")
                     else "satellite" if engine_node and node != engine_node
                     else "team"),
            "teams": [by_identifier[identifier]] if identifier in by_identifier else [],
            "comment": None,
        })
    return out

def _gcp_networks(resources, identifiers):
    """GCP records the per-run VPC and its subnets by name (no bridge, no node): the last
    dash segment names the role (`-mgmt`, `-t<id>`, `-w<id>`, `-red`)."""
    by_identifier = {v: k for k, v in identifiers.items()}
    out = []
    for row in resources:
        kind, name = row.get("kind"), str(row.get("name") or "")
        if kind == "network":
            out.append({"name": name, "node": None, "kind": "vpc", "teams": [],
                        "comment": "per-run VPC"})
            continue
        if kind != "subnet":
            continue
        suffix = name.rsplit("-", 1)[-1]
        if suffix == "mgmt":
            role, comment = "mgmt", "engine management"
        elif suffix == "red":
            role, comment = "red", "red segment"
        elif suffix.startswith("t"):
            role, comment = "team", "team subnet"
        elif suffix.startswith("w"):
            role, comment = "transit", "team transit"
        else:
            role, comment = "subnet", ""
        identifier = suffix[1:] if suffix[:1] in ("t", "w") else ""
        out.append({"name": name, "node": None, "kind": role,
                    "teams": [by_identifier[identifier]] if identifier in by_identifier else [],
                    "comment": comment})
    return out

def _machines_from_resources(resources, state, teams, ws, document, platform="proxmox"):
    machines = {}
    engine = next((r for r in resources if r.get("kind") == "engine"), None)
    if engine:
        machines["scoring_engine"] = {
            "name": engine.get("name"), "vmid": engine.get("vmid"),
            "node": engine.get("node"),
            "mgmt_ip": state.get("engine_mgmt_ip") or None,
            "team_ips": [t["engine_ip"] for t in teams],
        }
    red01 = _red01(ws, state, document)
    if red01:
        machines["red01"] = red01
    template = next((r for r in resources if r.get("kind") == "engine_template"), None)
    if platform == "gcp":
        if template:
            machines["engine_template"] = {"name": template.get("name")}
    else:
        vmid = state.get("engine_template_vmid") or (template or {}).get("vmid")
        if vmid:
            entry = {"vmid": vmid}
            if template and template.get("node"):
                entry["node"] = template["node"]
            machines["engine_template"] = entry
    if platform == "gcp":
        goldens = state.get("golden_template_ids") or {}
        if goldens:
            machines["goldens"] = [{"name": f"golden-{name}"} for name in goldens]
    else:
        goldens = state.get("golden_template_ids")
        if not goldens:
            goldens = {str(r["name"])[len("golden-"):]: r.get("vmid")
                       for r in resources
                       if r.get("kind") == "golden" and r.get("vmid")
                       and str(r.get("name") or "").startswith("golden-")}
        if goldens:
            machines["goldens"] = ([{"name": name, "vmid": vmid} for name, vmid in goldens.items()]
                                   if isinstance(goldens, dict)
                                   else [{"vmid": vmid} for vmid in goldens])
    return machines

def _team_order(key):
    return int(key[4:]) if key.startswith("team") and key[4:].isdigit() else 0

def _fallback_ip(identifier, last_octet):
    return f"192.168.{identifier}.{last_octet}" if identifier and last_octet else None

def _red01(ws, state, document):
    """red01's identity: the document's `red` section (current engine), else the comp's
    bad-auto config, else the legacy assume-breach record."""
    red = document.get("red") or {}
    if isinstance(red, dict) and (red.get("vmid") or red.get("ip")):
        return {"vmid": red.get("vmid"), "ip": red.get("ip"), "node": red.get("node")}
    cfg = _yaml(ws / ".badauto-config.yaml")
    deploy = cfg.get("deploy") or {}
    breach = state.get("assume_breach") or {}
    vmid = deploy.get("red_vmid") or breach.get("vmid")
    ip = deploy.get("red_ip") or breach.get("red_ip")
    return {"vmid": vmid, "ip": ip} if vmid or ip else None

def _yaml(path):
    try:
        text = path.read_text()
    except OSError:
        return {}
    data = None
    try:
        data = json.loads(text)
    except ValueError:
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError:
            return {}
    return data if isinstance(data, dict) else {}

def _teardown(document):
    """The teardown section's run id and step NAMES — the difference between a retired range
    and one whose red01 (and the LLM key on it) is still out there.

    teardown/engine.py journals a step only once it actually completed, and never forgets
    one, so `done` is the live record of what this range's destroy has processed.
    """
    if not isinstance(document, dict):
        document = {}
    section = document.get("teardown") if isinstance(document.get("teardown"), dict) else {}
    done = section.get("done")
    if not isinstance(done, (list, dict, set, tuple)):
        done = {}
    return {"run_id": section.get("run_id"), "done": list(done), "red01_done": "red01" in done}

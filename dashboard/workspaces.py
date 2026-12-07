"""Run workspaces: seed a comp's definitions into the run dir the engine writes in.

The competitions repo is read-only definitions; every per-run output (state, generated
configs, evidence) accumulates in the workspace — the engine treats it as its comp dir via
--comp-dir. Fresh seeds strip any run-state leftovers so a workspace never starts life
looking like someone's old deploy.

`estate-state.json` is RUNTIME state above all else: it carries every generated password, the
run id (the ownership proof teardown/redeploy compare against) and the VM inventory the
destroy path walks. Copying one in from the definitions repo would make a fresh deploy adopt
a previous run's identity — the credential desync the engine's own ownership guards refuse to
touch.
"""

import re
import shutil
from pathlib import Path

COMPFILE_OVERRIDE_KEYS = frozenset({
    "portal",
    "portal_firewall_console",
    "portal_scoreboard_url",
    "remote_access",
    "apt_cache",
    "nakon_jobs",
    "red.c2",
    "red.assume_breach",
    "red.c2_engine",
    "red.c2_callback_port",
    "red01_vmid",
    "red01_ip",
})

# Per-run outputs the engine writes into the comp dir; a fresh seed must not copy these in
# from the definitions repo alongside the definitions.
_STATE_NAMES = {
    "teams.json", "event.conf", "linux.credlist", "credentials.txt", "portal.json",
    "portal-access.log", "estate-state.json", ".deploy-timings.jsonl", ".deploy.lock",
    "known_hosts", "nakon-config.json", ".badauto-config.yaml", ".realm-c2-config.yaml",
    ".phase6-swept", ".postclone-swept", "passwords.json", "box_baseline.json",
    "domain_accounts.json", "box_vulns.json.pre-cyberfield-prune1", ".tlaloc-config.yaml",
    # The reading of one range's restore point. A fresh deploy takes its own; inheriting a copy
    # would make the next prepared reset compare its rollback against a different range.
    ".prepared-fingerprint.json",
}
_STATE_DIRS = {".automated-tests", "remote-access", "evidence", ".tlaloc-state", "red"}
# NOT state (they are DEFINITIONS the deploy reads): `pfsense/` holds the factory
# `pfsense-config-orig.xml` seed phase 5 clones from and `vyos/` the VyOS equivalent — skipping
# them left a workspace whose firewall bootstrap died on a missing seed file (2026-10-14,
# run-8482163b: "pfsense-config-orig.xml is missing"). The per-team config the deploy writes
# into those dirs is regenerated on every deploy, so copying them is safe.
_STATE_GLOBS = (".nakon-*", "*.log", "run*-archive-*", "persistence-evidence-*",
                ".prev-run-*", ".catalog-check-*")


def _is_state(name):
    from fnmatch import fnmatch
    return (name in _STATE_NAMES or name in _STATE_DIRS
            or any(fnmatch(name, g) for g in _STATE_GLOBS))


def seed_workspace(comp_src, run_dir):
    # Definitions -> run workspace. An existing workspace is left alone (resume /
    # verify / destroy all act on the state a prior run left behind).
    comp_src, run_dir = Path(comp_src), Path(run_dir)
    if run_dir.resolve() == comp_src.resolve():
        return run_dir
    if (run_dir / "Compfile").exists():
        return run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    for item in comp_src.iterdir():
        if _is_state(item.name):
            continue
        dst = run_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dst, symlinks=True)
        else:
            shutil.copy2(item, dst, follow_symlinks=False)
    return run_dir


def apply_compfile_overrides(ws, overrides):
    """Apply allowlisted per-run key overrides to the workspace's Compfile."""
    compfile = Path(ws) / "Compfile"
    if not compfile.is_file() or not overrides:
        return
    clean = {}
    for key, raw in overrides.items():
        if key not in COMPFILE_OVERRIDE_KEYS or raw is None:
            continue
        val = str(raw).replace("\r", " ").replace("\n", " ").strip()
        if val != "":
            clean[key] = val
    if not clean:
        return
    lines = compfile.read_text(encoding="utf-8").splitlines()
    seen = set()
    out = []
    for line in lines:
        m = re.match(r"^\s*([A-Za-z0-9_.-]+)(?:\s+.*)?$", line)
        if m and m.group(1) in clean:
            k = m.group(1)
            if k not in seen:
                out.append(f"{k} {clean[k]}")
                seen.add(k)
            continue
        out.append(line)
    for k, v in clean.items():
        if k not in seen:
            out.append(f"{k} {v}")
    compfile.write_text("\n".join(out) + "\n", encoding="utf-8")


def release(run_dir, retired):
    """Discard a finished run's disposable engine worktree, holding the range's workspace.

    `<run_dir>/comp` is the range, not run scratch: the estate document carries the run id
    (the ownership proof), the teardown journal and the VM inventory a failed destroy must be
    re-run against, and it also holds the collected evidence. Deleting it while its range
    exists is what stranded four `teardown_failed` ranges with no sanctioned way to finish, so
    it is held for as long as the range is not retired. Even a retired range's workspace is
    only reclaimed as bare debris: the document and the evidence tree are the record a later
    template reclaim and the run page read.
    """
    run_dir = Path(run_dir)
    shutil.rmtree(run_dir / "engine", ignore_errors=True)
    comp = run_dir / "comp"
    if (retired and not (comp / "estate-state.json").exists()
            and not (comp / ".automated-tests").exists()):
        shutil.rmtree(comp, ignore_errors=True)

"""Find the verdict a run actually earned, without letting it inherit a neighbour's.

The harness writes `test.json` (identity + `verdict`) beside `INTERACTION.md` in the scrim's
own folder, and the scrim flushes a copy under the run dir's `evidence/` when the workspace is
about to be destroyed. A run may legitimately own the *older* workspace's set (a destroy of a
range a scrim measured), but it must never inherit one:

    a set counts for this run only when its `test.json` was created between the run's start
    (minus a minute) and its end (plus five), i.e. while this run held the workspace.

That rule is what three archived run records were missing: run-c70db885 (a clean deploy) was
labelled FAILED RUN from another run's scrim, run-d64dd282 carried a NO INTERACTION it never
produced, and run-e60de9ce carried a GREEN. Same workspace, different run.
"""

import json
import time
from pathlib import Path

SLACK_BEFORE = 60      # the harness writes test.json a few seconds after the driver starts
SLACK_AFTER = 300      # evidence flush + report ingest land after the process exits

# Evidence archives are also where the engine stores secret material: a scrim's
# `blue-*/scrim.env` carries every password, `.jars/admin.jar` a live admin session, and
# collection keeps keys/creds beside the reports. The archive is served file-by-file, so
# these shapes must never be selectable (F-058).
_SECRET_SUFFIXES = (".env", ".jar", ".key", ".pem", ".p12", ".pfx", ".jks", ".keystore")
_SECRET_NAMES = frozenset({"credentials.txt", "passwords.json", ".deploy_state.json",
                           "event.conf", "linux.credlist", "id_rsa", "id_ed25519"})


def servable_artifact(root, rel):
    """The resolved file `rel` under `root`, or None when it is outside or secret-shaped."""
    root = Path(root).resolve()
    path = (root / rel).resolve()
    if root not in path.parents or not path.is_file():
        return None
    if path.name in _SECRET_NAMES or path.name.lower().endswith(_SECRET_SUFFIXES):
        return None
    return path


def _created(test):
    raw = test.get("created_at")
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return time.mktime(time.strptime(raw[:19], fmt))
            except ValueError:
                continue
    return None


def _read(path):
    try:
        test = json.loads((path / "test.json").read_text())
    except (OSError, ValueError):
        return None
    # Shape-check what parsed: a test.json that is a top-level list/scalar, or whose
    # "verdict"/"created_by" is not an object, used to crash with AttributeError on
    # .get — the except above never caught it (finding 221). Degrade to None.
    if not isinstance(test, dict):
        return None
    verdict = test.get("verdict")
    if not isinstance(verdict, dict):
        verdict = {}
    gates = {"pass": verdict.get("gates_passed"), "fail": verdict.get("gates_failed"),
             "na": verdict.get("gates_na")}
    created = _created(test)
    if created is None:
        try:
            created = path.stat().st_mtime
        except OSError:
            created = None
    created_by = test.get("created_by")
    worktree = (created_by.get("worktree") if isinstance(created_by, dict) else None) or ""
    launched_by = None
    parts = Path(worktree).parts
    if "runs" in parts and len(parts) > parts.index("runs") + 1:
        launched_by = parts[parts.index("runs") + 1]
    return {
        "key": path.name,
        "worktree": worktree or None,
        "launched_by": launched_by,
        "path": str(path),
        "verdict": verdict.get("status"),
        "score": verdict.get("score"),
        "gates": {k: v for k, v in gates.items() if v is not None} or None,
        "engine_run_id": test.get("run_id"),
        "created": created,
        "kind": test.get("kind"),
    }


def candidate_sets(run_dir):
    """Every evidence set under a run dir, in the two places the harness writes them."""
    run_dir = Path(run_dir)
    out = []
    for pattern in (run_dir / "evidence", run_dir / "comp" / ".automated-tests"):
        if not pattern.is_dir():
            continue
        for entry in sorted(pattern.iterdir()):
            if entry.is_dir() and (entry / "test.json").exists():
                out.append(entry)
    return out


def latest_verdict(run_dir, started_at=None, ended_at=None, run_id=None):
    """The newest verdict this run could have earned, or None.

    `run_id` is the dashboard run id: when a set names a different launcher in
    `created_by.worktree`, it belongs to that run and is rejected regardless of timing.
    `started_at`/`ended_at` are epoch seconds from the run record; when either is unknown the
    time filter is skipped (a manual invocation looking at a directory), never guessed.
    """
    if not run_dir:
        return None
    lo = (started_at - SLACK_BEFORE) if started_at else None
    hi = (ended_at + SLACK_AFTER) if ended_at else None
    best = None
    for path in candidate_sets(run_dir):
        found = _read(path)
        if not found or not found["verdict"]:
            continue
        if run_id and found["launched_by"] and found["launched_by"] != run_id:
            continue           # another run's set in the same workspace — never inherited
        if lo is not None and found["created"] is not None and found["created"] < lo:
            continue
        if hi is not None and found["created"] is not None and found["created"] > hi:
            continue
        if best is None or (found["created"] or 0) >= (best["created"] or 0):
            best = found
    return best


def backfill(store, apply=False):
    """Record each finished run's verdict from the evidence it already owns.

    Run once after the schema migration so the board tells the truth about history, and
    again after any bulk move (the reader follows `run_dir`). Dry-run unless `apply`.
    """
    import json as _json
    out = {"would_update": [], "updated": []}
    for run in store.list_runs():
        if run.get("verdict") or not run.get("run_dir") or run.get("state") in ("queued", "running"):
            continue
        found = latest_verdict(run["run_dir"], run.get("started_at"), run.get("ended_at"),
                               run_id=run["id"])
        if not found:
            continue
        record = {"id": run["id"], "verdict": found["verdict"], "score": found["score"],
                  "evidence_key": found["key"]}
        if not apply:
            out["would_update"].append(record)
            continue
        store.update_run(run["id"], verdict=found["verdict"], score=found["score"],
                         gates=_json.dumps(found["gates"], sort_keys=True)
                         if found.get("gates") else None,
                         evidence_key=found["key"],
                         engine_run_id=found.get("engine_run_id"))
        out["updated"].append(record)
    return out


def main(argv=None):
    import argparse
    from dashboard import config
    from dashboard.store import Store
    from pathlib import Path

    ap = argparse.ArgumentParser(prog="python3 -m dashboard.evidence",
                                 description="Record scrim verdicts on their runs.")
    ap.add_argument("--backfill", action="store_true", help="scan finished runs")
    ap.add_argument("--apply", action="store_true", help="write (default dry run)")
    ap.add_argument("--data-dir")
    args = ap.parse_args(argv)
    with config.env_scope():
        data = Path(args.data_dir) if args.data_dir else config.data_dir()
        store = Store(data / "dashboard.sqlite3")
        if not args.backfill:
            ap.error("use --backfill (dry run) or --backfill --apply")
        result = backfill(store, apply=args.apply)
        print(__import__("json").dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())

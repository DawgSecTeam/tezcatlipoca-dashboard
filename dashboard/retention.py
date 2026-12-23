"""Sanctioned retention: retire-gated moves AND bulk relocation of a data dir's run dirs.

The ops host grew an ad-hoc `retired-runs/<date>/` tree while something outside both repos
deleted four run dirs' `comp/` — the estate document, the run id (the ownership proof) and the
evidence tree live there, so a deleted workspace strands its range. This module is the
deletion-free replacement: a run may only be archived once its range is retired (the same
predicate `/api/ranges/retire` records), and the whole run dir — `comp/` and its evidence
included — is MOVED, never deleted.

Two operations, both deletion-free:

* `run-abc123` — move ONE run dir to `<data>/retired-runs/<date>/`, after the same retire
  check `/api/ranges/retire` records. This is the per-run gate.
* `--relocate --archive DIR` — move EVERY run dir that does not belong to a live/building
  range out of `<data>/runs/` into `DIR/<run-creation-date>/<run-id>/`, then rewrite the
  paths the service stores (`run_dir`, `log_path`, `params.comp_dir` /
  `params._destroy_comp_dir`, `range_retires.range_key`, `range_tokens.range_key`) so the
  board, `/api/runs/{id}/log`, artifacts and diagnosis keep resolving. Dry-run unless
  `--apply`. This is the 2026-12-01 archive of 27 GB / 246 run dirs, promoted from a one-off
  script so the next bulk move is the same code path, with the same ownership guard: a live
  range's workspace never moves.

Usage (dashboard data comes from TEZ_DASHBOARD_DATA, else `<repo>/data`):

    python3 -m dashboard.retention run-abc123 [--data-dir DIR] [--date YYYY-MM-DD]
    python3 -m dashboard.retention --relocate [--archive DIR] [--data-dir DIR] [--apply]

The four run dirs already under `retired-runs/2026-10-15/` are an ops step, not this code's.
"""

import argparse
import json
import os
import shutil
import sqlite3
import sys
import time
from datetime import date
from pathlib import Path

from dashboard import config, ranges
from dashboard.runner import RunRefused, artifacts_root
from dashboard.store import Store

RETIRED_DIR = "retired-runs"


class RetentionRefused(RunRefused):
    """The run may not be archived: not retired, already archived, missing, or still active."""


def _store_db_path(store, data):
    """The sqlite file behind `store`, read from the connection itself (PRAGMA database_list).

    Not derived from the `data_dir` argument: a caller whose data_dir points at a
    different directory would make _rewrite_paths open a fresh EMPTY database there
    (sqlite creates the file on connect) and fail on the missing `runs` table — after
    the move already happened. Falls back to the conventional name for store-like
    objects without a real connection.
    """
    try:
        for row in store._db.execute("PRAGMA database_list"):
            if row[1] == "main" and row[2]:
                return row[2]
    except (AttributeError, sqlite3.Error):
        pass
    return str(Path(data) / "dashboard.sqlite3")


def archive_run(store, run_id, data_dir=None, day=None):
    """Move `run_id`'s run dir to `<data>/retired-runs/<date>/<name>`, after the retire check.

    Returns a JSON-able record of the move. The run dir is never touched while its range is
    not retired, so an active range's `comp/` (the only place its ownership/teardown journal
    lives) cannot be moved out from under it.
    """
    run = store.get_run(run_id)
    if not run:
        raise RetentionRefused(f"no such run: {run_id}")
    key = ranges.range_key(run)
    rng = next((r for r in ranges.build_ranges(store) if r["key"] == key), None)
    if rng is None:
        raise RetentionRefused(f"run {run_id} does not belong to a known range")
    if rng["state"] != "retired":
        # Same gate as POST /api/ranges/retire: retirement is a recorded fact, never assumed
        # from a missing workspace or a failed deploy.
        raise RetentionRefused(
            f"the range at {rng['key']} is {rng['state']}, not retired — retire it first "
            f"(POST /api/ranges/retire, or a successful full destroy)")
    src = Path(run["run_dir"])
    data = Path(data_dir) if data_dir else config.data_dir()
    retired_root = data / RETIRED_DIR
    if retired_root.resolve() in src.resolve().parents:
        raise RetentionRefused(f"run {run_id} is already archived at {src}")
    if not src.is_dir():
        raise RetentionRefused(f"run {run_id} has no run dir at {src} — nothing to archive")
    busy = [r["id"] for r in store.list_runs()
            if Path(r["run_dir"]) == src and r["state"] in ranges.IN_FLIGHT]
    if busy:
        raise RetentionRefused(
            f"run dir {src} is held by an in-flight run ({', '.join(busy)}) — wait for it")
    dest = retired_root / (day or date.today().isoformat()) / src.name
    if dest.exists():
        raise RetentionRefused(f"refusing to overwrite the existing archive {dest}")
    # Evidence is archived by the MOVE itself: `artifacts_root` (comp/.automated-tests) is
    # inside the run dir and travels with it. Nothing is copied out or deleted.
    evidence = artifacts_root(run)
    files = sum(1 for path in evidence.rglob("*") if path.is_file()) if evidence.is_dir() else 0
    archived_evidence = (dest / evidence.relative_to(src) if src in evidence.parents
                         else evidence)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    # The move invalidates every stored path that pointed into the run dir. Without this
    # rewrite get_run keeps answering the OLD run_dir/log_path/params, so /api/runs/{id}/log,
    # artifacts and diagnosis all resolve to a directory that no longer exists — the bulk
    # relocate path has always rewritten (below); the per-run archive never did (finding 223).
    # The single-entry map keys on the run dir NAME, which is the run id and unique.
    _rewrite_paths(_store_db_path(store, data), {src.name: str(dest)}, [])
    return {
        "run_id": run_id,
        "range": rng["key"],
        "from": str(src),
        "to": str(dest),
        "evidence": str(archived_evidence) if archived_evidence.exists() else None,
        "evidence_files": files,
    }


MANIFEST = "MANIFEST.json"
KEPT_STATES = ("live", "building")


def _live_workspaces(store):
    """Workspace -> state for every range a move must not touch."""
    return {rng["key"]: rng["state"] for rng in ranges.build_ranges(store)
            if rng["state"] in KEPT_STATES}


def _created(store, name, entry):
    row = next((r for r in store.list_runs() if Path(r["run_dir"]).name == name), None)
    stamp = (row or {}).get("created_at") or (
        os.path.getmtime(entry / "run.log") if (entry / "run.log").exists()
        else os.path.getmtime(entry))
    return time.strftime("%Y-%m-%d", time.localtime(stamp))


def plan_relocate(store, data_dir=None, archive_dir=None):
    """What `relocate` would move and what it would leave, without touching anything.

    Returns `{"moves": [(src, dest, day)], "kept": [(src, state)], "in_flight": [run_id]}`.
    A live/building range's run dir is never a candidate: its workspace holds the estate
    document every teardown reads.
    """
    data = Path(data_dir) if data_dir else config.data_dir()
    runs = data / "runs"
    archive = Path(archive_dir) if archive_dir else Path.home() / "tez-run-archive"
    in_flight = [r["id"] for r in store.list_runs() if r["state"] in ranges.IN_FLIGHT]
    keep = _live_workspaces(store)
    keep_dirs = {Path(k).parent for k in keep}
    moves, kept = [], []
    for entry in sorted(runs.iterdir()) if runs.is_dir() else []:
        if not entry.is_dir():
            continue
        if entry in keep_dirs:
            kept.append((entry, keep.get(str(entry / "comp"), "live")))
            continue
        day = _created(store, entry.name, entry)
        moves.append((entry, archive / day / entry.name, day))
    return {"moves": moves, "kept": kept, "in_flight": in_flight, "archive": archive,
            "data": data}


def _rewrite_paths(db_path, moved, in_flight):
    """Repoint every stored path at the archive. Idempotent; only rewrites what exists."""
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    counts = {"run_dir": 0, "log_path": 0, "params": 0, "range_keys": 0}
    for row in con.execute("select id, run_dir, log_path, params from runs").fetchall():
        new = moved.get(Path(row["run_dir"]).name if row["run_dir"] else None)
        changed = False
        if new and row["run_dir"] != new:
            con.execute("update runs set run_dir=? where id=?", (new, row["id"]))
            counts["run_dir"] += 1
            changed = True
        if new and row["log_path"]:
            want = str(Path(new) / "run.log")
            if row["log_path"] != want and not Path(row["log_path"]).exists():
                con.execute("update runs set log_path=? where id=?", (want, row["id"]))
                counts["log_path"] += 1
                changed = True
        try:
            params = json.loads(row["params"] or "{}")
        except ValueError:
            params = {}
        for key in ("comp_dir", "_destroy_comp_dir"):
            val = params.get(key)
            if not isinstance(val, str):
                continue
            parts = Path(val).parts
            if "runs" not in parts:
                continue
            at = parts.index("runs") + 1
            base, tail = parts[at], parts[at + 1:]
            dest = moved.get(base)
            if dest:
                params[key] = str(Path(dest).joinpath(*tail)) if tail else dest
                counts["params"] += 1
                changed = True
        if changed:
            con.execute("update runs set params=? where id=?", (json.dumps(params), row["id"]))
    for table in ("range_retires", "range_tokens"):
        for row in con.execute(f"select range_key from {table}").fetchall():
            parts = Path(row["range_key"]).parts
            if "runs" not in parts:
                continue
            base = parts[parts.index("runs") + 1]
            dest = moved.get(base)
            if dest:
                con.execute(f"update {table} set range_key=? where range_key=?",
                            (str(Path(dest) / parts[-1]), row["range_key"]))
                counts["range_keys"] += 1
    con.commit()
    con.close()
    return counts


def relocate(store, data_dir=None, archive_dir=None, apply=False):
    """Move every non-live run dir into `archive_dir/<date>/`, then rewrite stored paths."""
    plan = plan_relocate(store, data_dir, archive_dir)
    if plan["in_flight"]:
        raise RetentionRefused(
            "refusing to relocate while runs are in flight (%s) — wait for them"
            % ", ".join(plan["in_flight"]))
    summary = {"moved": {}, "kept": {e.name: st for e, st in plan["kept"]},
               "archive": str(plan["archive"]), "applied": bool(apply)}
    if not apply:
        summary["would_move"] = [str(src) for src, _, _ in plan["moves"]]
        return summary
    archive = plan["archive"]
    archive.mkdir(parents=True, exist_ok=True)
    for src, dest, _ in plan["moves"]:
        if dest.exists():
            raise RetentionRefused(f"refusing to overwrite the existing archive {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        summary["moved"][src.name] = str(dest)
    summary["db"] = _rewrite_paths(plan["data"] / "dashboard.sqlite3", summary["moved"],
                                   plan["in_flight"])
    (archive / MANIFEST).write_text(json.dumps(
        {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
         "moved": summary["moved"], "kept": summary["kept"]}, indent=1))
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python3 -m dashboard.retention",
        description="Retire-gated retention: move a retired run's dir to retired-runs/<date>/.")
    parser.add_argument("run_id", nargs="?",
                        help="the run to archive (its range must already be retired)")
    parser.add_argument("--data-dir", help="dashboard data dir (default TEZ_DASHBOARD_DATA)")
    parser.add_argument("--date", help="archive date folder, YYYY-MM-DD (default today)")
    parser.add_argument("--relocate", action="store_true",
                        help="bulk: move every run dir whose range is not live/building")
    parser.add_argument("--archive", help="relocate destination (default ~/tez-run-archive)")
    parser.add_argument("--apply", action="store_true",
                        help="with --relocate: execute (default is a dry run)")
    args = parser.parse_args(argv)
    with config.env_scope():
        return _run_cli(args, parser)


def _run_cli(args, parser):
    data = Path(args.data_dir) if args.data_dir else config.data_dir()
    store = Store(data / "dashboard.sqlite3")
    try:
        if args.relocate:
            result = relocate(store, data_dir=data, archive_dir=args.archive,
                              apply=args.apply)
        else:
            if not args.run_id:
                parser.error("give a run id, or --relocate for a bulk move")
            result = archive_run(store, args.run_id, data_dir=data, day=args.date)
    except RetentionRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

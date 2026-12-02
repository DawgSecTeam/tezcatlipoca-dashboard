#!/usr/bin/env python3
"""Replay the 2026-12 gate changes over archived scrim sets: old verdict vs new.

The archive is the only ground truth for "did the new gate table change an outcome, and for
the right reason". Usage:

    python3 analysis/replay_gates.py [--only run-XXXX] [--json]

Reads every archived evidence set that carries a test.json and prints, per set: the verdict
the old code recorded, the verdict the new code produces, and the calibration it used.
"""

import argparse
import json
import sys
from pathlib import Path

ENGINE = "/home/hna/tezcatlipoca-dashboard/tezcatlipoca-engine"
sys.path.insert(0, ENGINE)

from scrim_report import render  # noqa: E402

ARCHIVE = Path.home() / "tez-run-archive"
REPO_SET = Path("/home/hna/tezcatlipoca-dashboard/tezcatlipoca-competitions")


def sets():
    for root in (ARCHIVE, REPO_SET):
        if not root.is_dir():
            continue
        for test in sorted(root.glob("**/.automated-tests/*/test.json")):
            yield test.parent
        for test in sorted(root.glob("*/evidence/*/test.json")):
            yield test.parent


def old_verdict(folder):
    try:
        test = json.loads((folder / "test.json").read_text())
    except (OSError, ValueError):
        return None, None
    v = test.get("verdict") or {}
    return v.get("status"), v.get("score")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="substring of the set/run name to replay")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rows = []
    for folder in sets():
        if args.only and args.only not in str(folder):
            continue
        old, old_score = old_verdict(folder)
        if not old:
            continue
        try:
            text, summary = render.build_report(folder)
        except Exception as exc:                      # a broken set must not stop the replay
            rows.append({"set": folder.name, "old": old, "new": f"ERROR {exc}"})
            continue
        cal = summary.get("calibration") or {}
        rows.append({
            "set": folder.name,
            "comp": folder.parents[2].name if "comp" in folder.parts else folder.parents[1].name,
            "old": old,
            "old_score": old_score,
            "new": summary.get("verdict"),
            "new_score": summary.get("score"),
            "window_min": round(cal.get("window_s", 0) / 60) if cal.get("window_s") else None,
            "cycles_affordable": cal.get("cycles"),
            "coverage_gap": (summary.get("coverage") or {}).get("gap"),
            "no_event": summary.get("no_event"),
            "unattributed": len(summary.get("unattributed_down") or []),
        })
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    for r in rows:
        if "new" not in r:
            print(f"{r['set']:26} old={r['old']:15} {r['new']}")
            continue
        changed = "  CHANGED" if r["old"] != r["new"] else ""
        extra = []
        if r["cycles_affordable"] is not None:
            extra.append(f"affords {r['cycles_affordable']} cycles")
        if r["coverage_gap"]:
            extra.append("coverage gap")
        if r["no_event"]:
            extra.append("no event")
        print(f"{r['set']:26} old={r['old']:15} new={r['new']:15} "
              f"score={r['new_score']} {'; '.join(extra)}{changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

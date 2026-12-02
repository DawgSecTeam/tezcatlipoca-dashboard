#!/usr/bin/env python3
"""The 2026-12-01 archive, kept as a thin wrapper on the sanctioned code path.

`dashboard.retention --relocate` is the operation (live-range guard, path rewrite,
MANIFEST, idempotent, dry-run by default). This script exists only so the command that
actually moved 246 run dirs stays reproducible from the analysis folder:

    python3 analysis/archive.py --plan
    python3 analysis/archive.py --run [--archive DIR]

Do not add behaviour here; change `dashboard/retention.py` instead.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashboard import config, retention  # noqa: E402
from dashboard.store import Store  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", action="store_true", help="execute (default is a dry run)")
    ap.add_argument("--plan", action="store_true", help="synonym for the default dry run")
    ap.add_argument("--archive", help="destination (default ~/tez-run-archive)")
    args = ap.parse_args(argv)
    config.load_env()
    data = config.data_dir()
    store = Store(Path(data) / "dashboard.sqlite3")
    try:
        out = retention.relocate(store, data_dir=data, archive_dir=args.archive,
                                 apply=bool(args.run))
    except retention.RetentionRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

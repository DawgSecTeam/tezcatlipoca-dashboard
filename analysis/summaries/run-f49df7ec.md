# run-f49df7ec — scrim-one-light / deploy (cancelled, rc=-15, 2026-11-17 16:51)

**One line:** A deploy cancelled at 7 min 19 s, mid-golden-clone in phase 4: three goldens were retagged for the run but only one resource is recorded, and the next deploy three minutes later had to reclaim the leftover.

## Facts
- engine `prep-snapshot` @ `6a9075572774` (same rev as run-e6ac9353); node `proxmox`, endpoint `https://10.0.0.150:8006`; 2 teams (152,153); `scoring_vmid=3300`; mgmt 10.0.0.254; `--hold-start`.
- DB: created 16:51:12 → ended 16:58:31 = **438 s**; rc=-15; stage `phase 4/8 golden_set`.
- Phase timestamps (dashboard events): p1 16:51:36, p2 16:51:36, p3 16:55:38, p4 16:57:53; `cancelling` 16:58:29, `cancelled` 16:58:31.
- Last log lines (`run.log:29,115-122`): engine template 3440 tagged `run-fcf6ad15`, golden 3450/3451/3452 ownership tags updated, `Cloning 3 golden box(es) from base templates...` then `[dashboard] cancelled rc=-15`.
- Estate at exit: **1 resource** (`engine_template` 3440), `last_phase=3`, `teardown_steps=0`; the three goldens being cloned are not in the resource list.
- Follow-up (`dashboard.sqlite3`): destroy run-387a1ee8 at 16:59:25 with `params.comp_dir .../run-f49df7ec/comp`, succeeded in 77 s; next deploy run-f77e1007 at 17:01:47 found `golden vmid 3450 (win02) holds an unconverted leftover of this competition's own build — phase 2 reclaims it` (`run-f77e1007/run.log:15`).
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-17/run-f49df7ec/`; paths below are run-relative.

## What happened
This was the operator's response to run-e6ac9353's address collision: a second attempt with an explicit 10.0.0.254. It reused the engine template, rebuilt the three goldens (hashes differed), and was cancelled while the clones were being created. The engine accepted SIGTERM and stopped without writing the in-flight clones into the estate; one minute later a separate destroy action ran against the same workspace, and 2.5 min after that the third deploy of the hour started. That third deploy found one unconverted golden leftover and reclaimed it in phase 2.

## Findings
- [engine] Cancellation is not resource-aware: at cancel time the log had already retagged goldens 3450-3452 to `run-fcf6ad15` and started cloning them (`run.log:115-120`), but `estate-state.json` lists only the engine template — a cancelled deploy under-records what it created, exactly what the next run had to discover (`run-f77e1007/run.log:15`).
- [engine] Recovery works but only partially: run-f77e1007's preflight identifies vmid 3450 as "an unconverted leftover of this competition's own build" and reclaims it, while 3451/3452 are not mentioned at all — whether they were destroyed by run-387a1ee8 or still exist is not visible in either log.
- [dashboard] Three lifecycle actions overlap on one workspace in three minutes: cancel at 16:58:31, destroy queued 16:59:25, deploy 17:01:47; nothing in the run rows shows they are serialised on the same `comp_dir`.
- [engine] The scoring engine restarted during phase 3's event push (`Container quotient-server Restarting` → `Started`, `run.log:108-109`), 1-3 min before the cancel; whether that restart is the normal reload or a crash is not stated, and no exit code is logged.
- [dashboard] The cancel is recorded only as `cancelled rc=-15`; the estate still says `last_phase=3` even though phase 4 had begun, so the dashboard's phase display lags the log.

## Loose ends
- What removed goldens 3451/3452 (the 16:59 destroy by tag, or the next deploy's reclaim) — the destruction log is a separate run and was not read.
- Why the operator cancelled at 16:58 (the next attempt was already queued 2 min later); the queue's cancel event carries no reason.

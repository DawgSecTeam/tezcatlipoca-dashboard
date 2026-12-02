# run-1ff5c0ca — cde-2026 / scrim (failed, rc=1, 2026-11-24 04:49)

**One line:** A scrim submitted against the live CDE-2026 range was refused at start because another scrim of that range already held the workspace lock; nothing ran.

## Facts
- engine `origin/prep-snapshot` @ a89c0faf6d6b; params skip_deploy/keep_range, 2 teams, duration_min 8, cycle_timeout 900, red+blue model k2-horizon-7b, comp_dir …/runs/run-24342034/comp
- duration 1 s (04:49:49 -> 04:49:50); no comp copy, no evidence, run.log 5 lines
- exit path (run.log:3): `ERROR: another scrim of this range is already running — scrim-_home_hna_tez-dashboard-data_runs_run-24342034_comp.lock held by pid 1890213 … Two scrims of one range collide on the fire test, on red01, and on the Quotient team sessions.`
  `[dashboard] failed rc=1` (run.log:5)
- DB row: failed, rc=1, error NULL, stage empty; action recorded as `scrim`

## What happened
The dashboard accepted a second scrim against the same range while another was live (the lock holder was the 04:48 scrim, run-2f39b62e, which ran to 04:53), created a run record, and the engine refused the start one second later. The refusal text is good and names the collision; nothing was deployed and no range was touched.
The range itself (run-24342034's CDE-2026) went on to produce run5/run6 verdicts (FAILED RUN, NO INTERACTION) from the scrim that did hold the lock.

## Findings
- [dashboard] No serialisation at submit: the dashboard queued and recorded a scrim of a range another scrim was running on; the refusal is left to the engine and lands in the ledger as a `failed` run. The lock is per workspace, so the dashboard has the information (the run dir of the live scrim) needed to block it. Evidence: run.log:3 + dashboard.sqlite3 rows run-1ff5c0ca (04:49) and run-2f39b62e (04:48-04:53).
- [dashboard] `failed`/rc=1 is the wrong outcome for a run that never started — there is no `refused` state, and `error` is NULL, so the record reads like a scrim that ran and failed. Evidence: run.log:5 + DB row.
- [dashboard] **The scrim lock is scrim-vs-scrim only, not scrim-vs-lifecycle**: while the lock holder `run-2f39b62e` was live on this workspace (04:48:17→04:53:18), `run-7964db46` ran a `cde-2026` **redeploy to `succeeded rc=0` at 04:49:47.8** against the same host and rolled boxes under the running scrim. The engine's per-workspace scrim lock did not stop a redeploy from mutating the range a scrim was measuring.
- nothing notable about the engine path: it refused the second scrim cleanly in 1 s and named the holder pid.

## Loose ends
- Which of the 04:4x scrims held pid 1890213 is inferred from DB timing (run-2f39b62e 04:48-04:53), not from the lock file.

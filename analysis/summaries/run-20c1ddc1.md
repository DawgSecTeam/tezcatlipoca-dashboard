# run-20c1ddc1 — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-19 13:28)

**One line:** The same prepared redeploy of the same scrim-one-light range as run-26e6217e, run
from the `fix/scrim-core-2h` branch: 8 VMs back to `tz-ready`, red held, scoreboard up — a clean
success and the only run of this batch on a non-main branch.

## Facts
- engine `origin/fix/scrim-core-2h` @ `89d8a501ec05` (`analysis/digests/run-20c1ddc1.md:3`) — the
  batch's only non-`main`/`prep-snapshot` ref; log
  `/home/hna/tez-dashboard-data/runs/run-20c1ddc1/run.log` (2 KB, 38 lines; no comp copy, no
  evidence tree).
- cmd: `redeploy-competition.py --comp-dir .../run-4e8b3eca/comp --yes --mode prepared` (run.log:2);
  banner `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd engine-mgmt=10.0.0.254`.
- `6 of 6 box(es)`: team1 1720/1721/1722 (`192.168.152.3/.4/.6`), team2 1730/1731/1732
  (`192.168.153.3/.4/.6`), all tagged `comp-scrim-one-light, run-c5625d98, tezcatlipoca`, snapshots
  `tz-base, tz-ready` (run.log:10-16).
- `Prepared: 8 VM(s) reset to the built-but-unarmed state`; `http://10.0.0.254/api/login responded
  (after 7 attempt(s))` (run.log:16-21).
- Window 13:28:13 → 13:35:01 ≈ 6 m 48 s — ~1 min 43 s slower than the identical prep-snapshot run
  run-26e6217e (`dashboard.log`). No verdict/gate table (not a scrim).
- Exit path: `red01 : tlaloc.service stopped and disabled — the range is held` / `red01 : C2
  listeners reconciled onto the main server` / `Redeployed 6 box(es) in mode 'prepared'` /
  `[dashboard] succeeded rc=0` (run.log:18-25,37).

## What happened
Functionally a rerun of run-26e6217e on the same workspace: rollback of 6 boxes + engine + red01 to
`tz-ready`, gateway SSH re-probes, 7-try wait for the scoreboard login, tlaloc stopped and disabled,
C2 listeners reconciled onto the main server, re-arm hint for `run-4e8b3eca/comp`. The engine head
differs (`fix/scrim-core-2h`, a scrim-length branch) and the log is otherwise identical down to the
attempt counts — including the same `reachable` line ordering (153.3, 152.3, 152.6, 153.4, 153.6,
152.4) as run-26e6217e's (152.3, 153.3, 153.4, …), so the probe order is nondeterministic and the
outcome is not.

## Findings
- [engine] Branch `fix/scrim-core-2h` produced no observable difference in the redeploy path
  (byte-comparable tail vs run-26e6217e run.log:10-37) — expected for a scrim-side fix, but it
  means this run validates nothing about that branch. Evidence: both run.logs' identical
  `Prepared: 8 VM(s)` / `Redeployed 6 box(es)` blocks.
- [engine] Reachability probe ordering differs between two runs of the same 6 boxes
  (run.log:10-15 here vs run-26e6217e run.log:10-15): probes are concurrent/unordered, so log-based
  timing analysis of "which box was slow" is not possible from these lines.
- [dashboard] Second successful prepared redeploy of the same foreign workspace
  (`run-4e8b3eca/comp`), 5 days after the first; the dashboard lets a redeploy be re-issued against
  a range with no re-ownership check, which is fine here and is the mechanism that keeps a held
  range reusable across many scrim attempts.
- [comp:scrim-one-light] Range stayed **held and unarmed** after the run by design (`tlaloc.service`
  stopped+disabled, run.log:18): nothing red-side runs until `competition-ops.py start`. Any
  "red did nothing" finding in a later scrim of this range should check for a missed re-arm before
  blaming the agent.
- [tlaloc] nothing notable — no red execution in a redeploy.

## Loose ends
- The extra ~1 m 43 s vs run-26e6217e: queue/step timing only, no log evidence of a slower
  rollback; would need the workspace's `.deploy-timings.jsonl`.
- Whether the C2 reconciliation on this branch differs at all from prep-snapshot's; not observable
  from a 38-line log.

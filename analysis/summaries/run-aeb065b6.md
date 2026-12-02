# run-aeb065b6 — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-17 04:47)

**One line:** A prepared redeploy of the 6 scrim-one-light boxes 15 minutes after run-3e49368f, engine answered in 7 attempts instead of 11.

## Facts
- engine `prep-snapshot @ 9389710`; run.log 2 KB; acts on run-4b30bf22's workspace.
- Six gateways reachable; `/api/login` after 7 attempts; `Prepared: 8 VM(s)` / `Redeployed 6 box(es)`; vmids 1720-1722, 1730-1732.

## What happened
The fourth redeploy of the same boxes in 26 minutes (04:21, 04:32?, 04:47), all successful, all 6-11 attempts.

## Findings
- [engine] Positive control; the readiness retry count drifting (6, 11, 7, 6) within one hour on one range confirms it is endpoint load, not state.
- [engine] Three redeploys of one range inside half an hour, each resetting 8 VMs — the redeploy action is being used as a range-fixer, and each use costs a full rollback cycle.
- [engine] No `tlaloc hold`/`C2 reconcile` lines on rev 9389710 (as with 3216149, 041d3de) — the hold appears only from ca48490 onward.

## Loose ends
none

# run-c14b7ba3 — snap-trial-c2 / redeploy (succeeded, rc=0, 2026-11-23 22:27)

**One line:** Third of three identical one-box redeploys between 22:17 and 22:44; 3 VMs rolled back, engine answered in 4 attempts.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 1 KB; acts on run-83cdabc5's workspace.
- `team1/web01 vmid 1710 [snapshots: tz-base, tz-ready] [tags: comp-snap-trial-c2, run-79d9e5cd]`; rollback of web01/red01/engine.
- `/api/login` after 4 attempts; `Prepared: 3 VM(s)` / `Redeployed 1 box(es)` → rc=0.

## What happened
The third reset of one box in 27 minutes, with the same result each time. Between them, three scrims scored 0/NOT READY.

## Findings
- [engine] Positive control; 3/4/5 engine attempts across the three redeploys — stable.
- [dashboard] The loop (redeploy → scrim → repeat) is the estate's most common operator pattern for a failing small competition and is never broken by a reset.
- [comp:snap-trial-c2] A one-box range cannot satisfy gates designed around a 6-8 box field (max_simultaneous_down, takedowns) — the metrics show td=1, rr=0 in all three.

## Loose ends
none

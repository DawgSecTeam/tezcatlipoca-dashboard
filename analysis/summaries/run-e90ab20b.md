# run-e90ab20b — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-23 18:16)

**One line:** A standard scrim-one-light redeploy on 1fa29da, 6 engine attempts, 10 minutes before the failed scrim run-bb9b2f91 was torn down.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 2 KB; acts on run-c70db885's workspace.
- Six gateways reachable; `/api/login` after 6 attempts; `tlaloc stopped and disabled`; `C2 listeners reconciled`.
- `Prepared: 8 VM(s)` / `Redeployed 6 box(es)`; vmids 1720-1722, 1730-1732 → rc=0.

## What happened
One of five redeploys of this exact range on 2026-11-23 (16:00 destroy, 18:04 failed rollback, 18:16 this, 18:33, 19:04 destroy) — the range was churned hard that evening.

## Findings
- [engine] Positive control; the sequence around it shows the operator cycling reset → scrim → reset on a range whose scrims kept failing (18:41 `FAILED RUN`, 21:23 `NOT READY` 11/12 — the best score of the recent era).
- [engine] `C2 listeners reconciled` present on 1fa29da, so the hold is complete.
- [dashboard] Five lifecycle actions on one range in three hours with no serialisation.

## Loose ends
none

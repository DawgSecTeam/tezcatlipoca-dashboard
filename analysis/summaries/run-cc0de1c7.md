# run-cc0de1c7 — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-16 18:17)

**One line:** A scrim-one-light redeploy between two refused scrims (run-883cc198, run-c6d0ab72), which reset the boxes but could not fix the misconfig gate.

## Facts
- engine `prep-snapshot @ b410f18`; run.log 2 KB; acts on run-4b30bf22's workspace.
- Six gateways reachable; `/api/login` after 6 attempts; `Prepared: 8 VM(s)` / `Redeployed 6 box(es)` → rc=0.
- No `tlaloc hold`/`C2 reconcile` lines (rev predates them).

## What happened
The middle of a sequence: refused scrim (18:11) → redeploy (18:17) → refused scrim (18:23) for the same misconfig reason. The redeploy reset the boxes but the misconfig did not return.

## Findings
- [engine] **A prepared redeploy cannot repair a missing misconfig**: it restores boxes to `tz-ready`, and if the misconfig was never in the golden, the reset preserves the defect. The operator's reflex (redeploy) is structurally unable to fix this failure class.
- [engine] The run is rc=0 and gives no hint that the next scrim will fail; nothing verifies the misconfig post-redeploy.
- [engine] Rev b410f18 has no `tlaloc hold`/`C2 reconcile`, consistent with the pre-ca48490 pattern.

## Loose ends
none

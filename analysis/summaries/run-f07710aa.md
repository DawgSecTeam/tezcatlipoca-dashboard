# run-f07710aa — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-16 18:03)

**One line:** The first of three scrim-one-light redeploys that evening (12 engine attempts), eight minutes before a scrim was refused for a lost misconfig.

## Facts
- engine `prep-snapshot @ b410f18`; run.log 2 KB; acts on run-4b30bf22's workspace.
- Six gateways reachable; `/api/login` after 12 attempts; no `tlaloc hold`/`C2 reconcile` (rev predates them).
- `Prepared: 8 VM(s)` / `Redeployed 6 box(es)` → rc=0.

## What happened
The reset at 18:03 was followed by refused scrims at 18:11 (misconfig) and 18:23 (misconfig) — the redeploy could not restore the missing misconfig (see run-cc0de1c7).

## Findings
- [engine] **A prepared redeploy cannot repair a missing misconfig** — the box resets to `tz-ready`, which is exactly the broken state. Three resets that evening produced no passing scrim.
- [engine] Rev b410f18 lacks the hold/reconcile lines, so "prepared" on this rev means "reset but red not explicitly held".
- [engine] `12 attempt(s)` readiness vs 6 for the run before it — variance again.

## Loose ends
none

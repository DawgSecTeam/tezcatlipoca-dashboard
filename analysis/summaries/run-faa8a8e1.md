# run-faa8a8e1 — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-17 05:36)

**One line:** A scrim-one-light redeploy on rev cabeba0 that holds tlaloc but does **not** reconcile the C2 listeners.

## Facts
- engine `prep-snapshot @ cabeba0`; run.log 2 KB; acts on run-4b30bf22's workspace.
- Six gateways reachable; `/api/login` after 5 attempts; `red01: tlaloc.service stopped and disabled — the range is held`.
- **No `C2 listeners reconciled` line** (unlike 1fa29da/ca48490 runs).
- `Prepared: 8 VM(s)` / `Redeployed 6 box(es)` → rc=0.

## What happened
The hold is applied but the C2 listeners are not brought back — a partial hold that leaves red disarmed but also unarmed for the next start's listener expectations.

## Findings
- [engine] **`tlaloc hold` without `C2 reconcile` is a third behaviour variant**: revs show (no hold, no reconcile) → (hold, no reconcile: this) → (hold + reconcile: 1fa29da). The rebuild of the C2 on hold is a mid-November addition and old revs produce ranges whose state differs after an identical action.
- [engine] run-3f552b26/run-689c0e9c (dcd5c9a) fail *inside* `bring_up_listeners` — the reconcile step this rev skips is the one that breaks two other revs.
- [engine] Positive: 8 VMs reset, 6 gateways reachable, rc=0.

## Loose ends
Whether a range redeployed on this rev can still be started (the two subsequent scrims on 11-17 used different workspaces).

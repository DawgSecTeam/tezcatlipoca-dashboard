# run-d6ac5630 — cde-2026 / redeploy (succeeded, rc=0, 2026-11-24 04:53)

**One line:** A CDE redeploy that waited **20** engine attempts — the second-longest in the estate — and succeeded, 5 minutes after another attempt was refused by the engine lock.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 3 KB; acts on run-24342034's workspace.
- Gateways `.4/.5` on both subnets reachable; `/api/login responded (after 20 attempt(s))`; `tlaloc stopped and disabled`; `C2 listeners reconciled`.
- `Prepared: 10 VM(s)` / `Redeployed 8 box(es)`; vmids 1760-1763/1770-1773 → rc=0.

## What happened
Five minutes before, run-dcdf2759 and run-e533561c were both refused by the host-level scoring-engine lock. This run got through and then paid 20 readiness attempts.

## Findings
- [engine] **The lock refusal and the 20-attempt wait are the same contention**: the engine/endpoint was saturated at 04:44-04:53 by parallel CDE redeploys. The lock protects against the worst case (nakon wipe) but the readiness loop absorbs the slowdown until it nearly times out.
- [engine] Readiness waits on this range over 90 minutes: 1 (03:51), 6 (04:40), 15 (05:23), 20 (04:53) — non-monotone but trending worse; endpoint contention is the cause, not range state.
- [dashboard] Two lock-refused redeploys + one slow success in 9 minutes on one range: the queue submits parallel actions against one workspace without serialising them.

## Loose ends
none

# run-d3e66d04 — cde-2026 / redeploy (succeeded, rc=0, 2026-11-24 05:23)

**One line:** An 8-box CDE redeploy that needed **15** engine attempts after resetting 10 VMs, then held red and reported success.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 3 KB; acts on run-24342034's workspace.
- Gateways `.4/.5` on both team subnets reachable; `/api/login` after 15 attempts; `tlaloc stopped and disabled`; `C2 listeners reconciled`.
- `Prepared: 10 VM(s)` / `Redeployed 8 box(es)`; vmids 1760-1763, 1770-1773 → rc=0.

## What happened
Same action as run-9bff5c99 at 03:51 (1 attempt) and run-7964db46 at 04:40 (6 attempts) — three redeploys of one CDE range in 92 minutes with readiness waits of 1, 6 and 15.

## Findings
- [engine] Readiness attempts 1 → 6 → 15 across 92 minutes on the same range is a monotone slowdown: the engine's `/api/login` degrades with repeated full-range rollbacks. That is a resource/state effect the gate hides behind a retry count.
- [engine] Three full-range redeploys of one competition in 1.5 hours is the "reset loop" pattern again; none of the three is followed by a passing scrim (run-642c55e9 at 04:30 was cancelled, run-5662fa6d at 05:46 scored 0).
- [engine] Positive: the run did complete and every gateway was reachable.

## Loose ends
Whether the engine's slowness is disk-backed (hdd datastore) — the endpoint is the same for all ranges, and only CDE's 10-VM reset shows the 15-attempt tail.

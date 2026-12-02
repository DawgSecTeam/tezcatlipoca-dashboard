# run-1062d3da — cde-2026 / deploy (cancelled, rc=-15, 2026-11-23 23:08)

**One line:** A 2.5 GB CDE-2026 deploy cancelled in phase 7 — its leftovers then blocked the next deploy 27 seconds later, and the block was cleared outside the dashboard.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 254 KB; `comp/` kept; estate `run-aff5baca`, `last_phase 6`, 0 resources.
- Box configuration completed on all 8 boxes (cloud-init rc=2, auth, disk expansion, DNS, SELinux permissive).
- Exit: `[dashboard] cancelled rc=-15`. No `auto_reclaim` event follows (verified against `runs`/`events`).
- Immediately after: run-6c69008a refused in 2.6 s by 9 team VMIDs + scoring 3310 + `vmbr156/157`; cleared manually before run-24342034.

## What happened
The operator cancelled at phase 7; the dashboard's reclaim only fires for *failed* deploys, so nothing cleaned up. The next deploy was refused on a collision the operator then cleared by hand.

## Findings
- [dashboard] **A cancelled deploy reclaims nothing** and records no reason: rc=-15, empty `error`, no `auto_reclaim` event. Cancel and crash are indistinguishable, and both leave infrastructure.
- [engine] The vmid block (9 team VMIDs + 3310 + 2 bridges) was held for ~2 hours until manual cleanup — the exact condition that stalls the next attempt.
- [engine] 2.5 GB for a cancelled phase-7 deploy: `comp/red/intel/.../payloads` (frozen C2 payloads, ~48 MB × 16) dominate the archive.

## Loose ends
Who cleared the block between 01:39 and 01:52 — not in the DB, only in run-24342034's log ("all team vmids, and team bridges are free").

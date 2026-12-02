# run-9bff5c99 — cde-2026 / redeploy (succeeded, rc=0, 2026-11-24 03:51)

**One line:** A CDE-2026 redeploy where two boxes were "not reachable within timeout — continuing", yet the run reported success after one engine attempt.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 3 KB; acts on run-24342034's workspace.
- `WARNING: 192.168.156.4 not reachable within timeout — continuing` / `WARNING: 192.168.157.4 not reachable within timeout — continuing`, each followed by `guest agent (vmid 1762/1772): has IPv4 …, cloud-init status: done`.
- `/api/login responded (after 1 attempt(s))`; `Prepared: 10 VM(s)` / `Redeployed 8 box(es)`; team1/web01 (1762) and team2/web01 (1772) both listed → rc=0.

## What happened
Two web01 boxes did not answer the SSH/gateway probe in time; the redeploy took the guest agent's word for it (IP assigned, cloud-init done) and continued to success.

## Findings
- [engine] **A reachability timeout is downgraded to a warning when the guest agent vouches for the box** — a sensible trade in principle, but the resulting run is rc=0 with two boxes whose SSH was never proven. The scrim that follows needs SSH.
- [engine] Both failures are the *same box role* (web01) across both teams — a golden/config issue for web01, not two independent faults.
- [engine] `1 attempt` for the engine after resetting 10 VMs is the fastest in the estate and contrasts with 10-21 on other days: engine readiness is not the bottleneck, box reachability is.

## Loose ends
Whether the following scrim found web01 reachable (run-5662fa6d, 05:46, was on this rev) — its verdict was NO INTERACTION.

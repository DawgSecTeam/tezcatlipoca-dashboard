# run-de63a452 — scrim-one / redeploy (succeeded, rc=0, 2026-11-25 03:12)

**One line:** The last redeploy before the final scrim-one run: 9 VMs reset, 7 boxes, one gateway unreachable but vouched for by the guest agent, engine answered in 1 attempt.

## Facts
- engine `prep-snapshot @ a6cf536`; run.log 2 KB; acts on run-b3a3cb12's workspace.
- `WARNING: 192.168.158.8 not reachable within timeout — continuing`; `guest agent (vmid 1786): has IPv4 172.31.158.2, 192.168.158.1; cloud-init (cloud-init status unavailable)`.
- `/api/login` after 1 attempt; `tlaloc stopped and disabled`; `Prepared: 9 VM(s)` / `Redeployed 7 box(es)` → rc=0.

## What happened
The fw01 box (1786) has no reachable SSH but the guest agent reports two IPv4s including a 172.31.x management address, and cloud-init status is unavailable. The run continued and the next scrim scored `NO INTERACTION`.

## Findings
- [engine] **`cloud-init status unavailable` + unreachable + two IPs** on one box is a warning stack the run accepts; that box is a firewall in path for the competition. Same box role (fw01) as vyos-smoke's 600 s agent timeout — appliances are consistently the least verifiable boxes.
- [engine] `1 attempt` engine readiness on the estate's last redeploy, vs 20 nine days earlier — the endpoint is healthy when only one range is live, which supports the contention theory.
- [engine] Positive: 9 VM rollbacks and 7 boxes verified in under a minute of engine wait.

## Loose ends
none

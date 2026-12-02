# run-1a20c51d — sliver-practice-4box / plan (succeeded, rc=0, 2026-11-12 00:17)

**One line:** Plan-only preview of the 4-box sliver range: printed the four boxes and exited in 2 s without touching Proxmox.

## Facts
- engine `origin/main` @ 242bb9b3dd90; params `--plan-only --scoring-vmid 2700 --team-identifiers 165 --hold-start`, 1 team
- 4 boxes shown: dc01 + win01 (base-windows-server, 2 CPU/4096 MB/60 GB), web01 (base-ubuntu24.04, 1/2048/15 GB), db01 (base-debian13-lite, 1/2048/10 GB)
- duration 2 s (00:17:50 -> 00:17:52); no estate document created (`comp/` holds the definition only)
- exit path: `Nothing was deployed — no teardown, nothing created.` / `[dashboard] succeeded rc=0` (run.log:17-18)
- DB row: succeeded, rc=0, stage empty

## What happened
The operator asked for a plan. The engine reused the existing competition workspace, printed the box matrix from the Compfile and boxes.json, and restated that the run identity is minted at deploy time and stored in the competition's state document (which is why the plan can carry no run id). No preflight, no Proxmox mutation, no teardown.

## Findings
- nothing notable — the plan path is read-only, the state recorded (`succeeded`, rc=0) matches run.log:18.

## Loose ends
- The plan carries `--scoring-vmid 2700 --team-identifiers 165`, exactly the placement that later collided with another range (run-18dda7da); the plan does not check occupancy, so it cannot warn that the block is taken.

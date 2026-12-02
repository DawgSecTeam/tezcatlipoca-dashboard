# run-a8b26b0a — snap-trial-c2 / redeploy (succeeded, rc=0, 2026-11-23 16:33)

**One line:** A one-box snap-trial-c2 redeploy that rolled 3 VMs back and answered in 6 attempts, with the box's tags naming run `run-c813bc99`.

## Facts
- engine `main @ 337e699`; run.log 1 KB; acts on run-5644b571's workspace.
- `team1/web01 vmid 1710 192.168.151.4 [snapshots: tz-base, tz-ready] [tags: comp-snap-trial-c2, run-c813bc99]`.
- Rolled back web01/red01/engine; `/api/login` after 6 attempts; `tlaloc stopped and disabled`; `C2 listeners reconciled`.
- `Prepared: 3 VM(s)` / `Redeployed 1 box(es)` → rc=0.

## What happened
A clean one-box redeploy six minutes before run-9c40547b destroyed the same range.

## Findings
- [engine] Positive control; the snapshot/tag line again makes this the best-documented class of run.
- [engine] The tag names `run-c813bc99`, which is the **deploy's** run id while this redeploy's id is `run-a8b26b0a` — the ownership tag tracks the deploy, not the workspace's current action, which is why the tag-based guards in destroys compare against a run id that a redeploy cannot match.
- [engine] `3 VM(s)`/`1 box(es)` split again.

## Loose ends
none

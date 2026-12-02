# run-f3e3d0d6 — snap-trial / redeploy (succeeded, rc=0, 2026-11-13 13:45)

**One line:** A one-box snap-trial redeploy that rolled 3 VMs back and answered in 3 attempts — inserted between two starts of the same range.

## Facts
- engine `prep-snapshot @ c225f0c`; run.log 1 KB; acts on run-e7e5e1bf's workspace.
- `team1/web01 1710 192.168.151.4 [snapshots: tz-base, tz-ready] [tags: comp-snap-trial, run-de35eb33]`.
- Rolled back web01/red01/engine; `/api/login` after 3 attempts; `Prepared: 3 VM(s)` / `Redeployed 1 box(es)` → rc=0.

## What happened
At 13:41 a start succeeded, at 13:45 this redeploy reset the range, at 13:49 a start failed (red01 no route), at 13:53 a destroy ran. Four conflicting lifecycle actions in twelve minutes.

## Findings
- [dashboard] **The clearest lifecycle-conflict sequence in the estate**: start → redeploy (which stops tlaloc and rolls boxes back) → start (fails, red01 unreachable) → destroy. A redeploy between a start and a start is almost certainly the cause of the failed start.
- [engine] The redeploy's `Prepared` state stops and holds tlaloc, so a `start` immediately after should re-deploy implants — which is what run-a3fd8cc8 tried and failed at.
- [engine] Positive: the redeploy itself was correct and fast (3 attempts).

## Loose ends
Whether the 13:45 rollback is what removed red01's route at 13:49 — the timing is almost conclusive but the redeploy log does not mention red01's network.

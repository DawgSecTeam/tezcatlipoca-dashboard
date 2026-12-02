# run-da4006ea — snap-trial / destroy (succeeded, rc=0, 2026-11-13 13:53)

**One line:** A snap-trial destroy that lost red's verdict (red01 had no route), skipped two foreign VMs by tag, and destroyed 6 resources.

## Facts
- engine `prep-snapshot @ 850ae5b`; run.log 3 KB; acts on run-e7e5e1bf's workspace.
- `WARNING: red verdict capture failed (ssh: connect to host 10.0.0.249 port 22: No route to host) — the box still holds it`; then `red01 ok — destroyed red01 vmid 3460`.
- Tag guard skipped `1472` (`comp-cde-2026;run-9b5c556a`) and `1852` (`comp-sliver-practice-4box;run-c0f795c7`); destroyed its own `1710`.
- Artifacts archived to `…/run-de35eb33`; destroyed 6 incl. `golden-web01`, `engine_template`.

## What happened
Four starts (13:41-14:35) had just run against this range; the destroy came at 13:53, between two of them, and found red01 unreachable — the same box a start failed to seed 4 minutes earlier (run-a3fd8cc8, `No route to host`).

## Findings
- [engine] **A red01 that has no route is destroyed and its verdict lost rather than waited for**; the same unreachability killed a start four minutes earlier, so the estate had two symptoms of one broken red01 and no diagnosis.
- [engine] The destroy itself is correct (tag guard, pre-stop, 6 resources).
- [dashboard] Destroy submitted while starts are still being launched on the same range (13:41 start, 13:53 destroy, 14:23/14:29/14:35 starts) — no lifecycle serialisation at all.

## Loose ends
Why red01 (10.0.0.249) lost its route at 13:49-13:53 — a stopped VM or a network change — is the single question that would explain both failures.

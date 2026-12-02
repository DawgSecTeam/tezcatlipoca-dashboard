# run-3e8ae2aa — snap-trial-c2 / start (succeeded, rc=0, 2026-11-16 16:15)

**One line:** Clean start of a one-box snap-trial-c2 range: seed manifested, wipe kept 3/3, clock and scoring started, tlaloc released.

## Facts
- engine `prep-snapshot @ efefb47`; run.log 1 KB; acts on run-534ed5ca's workspace.
- `tlaloc: seed manifest proves 1 box(es) planted`; wipe: 4 never-touch paths, web01 (192.168.151.4) cleaned; `POST-WIPE plant integrity: 3/3`.
- Exit: `start=200`, `engine unpause=200`, `tlaloc loop released on red01 (10.0.0.249)` → `[dashboard] succeeded rc=0`.

## What happened
The normal start path, identical in shape to run-399305a8 and run-302a16d1 — the start action is the most reliably healthy code path in the estate across revs (`main`, `prep-snapshot`, `fix/scrim-core-2h`).

## Findings
- [engine] Positive control. The three guards (seed manifest, never-touch skip-list, post-wipe integrity) all present and passing.
- [engine] `seed manifest proves 1 box(es)` is printed as fact; later tlaloc journals in this estate claim more footholds than the manifest (run-fa766346: `footholds 8 / seed_boxes 8` vs manifest 1) — the manifest line is the trustworthy one.

## Loose ends
none

# run-ad578d0c — vyos-smoke / destroy (succeeded, rc=0, 2026-11-24 09:03)

**One line:** A clean vyos-smoke teardown (8 resources) that skipped a scrim-one-light VM by tag and captured red's verdict first.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 3 KB; acts on run-a1cab02d's workspace.
- Artifacts archived to `…/run-ae9e50c8`; `red01: capturing tlaloc's verdict on 10.0.0.246` → stopped → destroyed (vmid 3530).
- Tag guard: skipped `team1-web01 1721` (`comp-scrim-one-light;run-166a1729`); pre-stopped its own 1790/1791.
- Destroyed 8: 2 boxes, `golden-web01`, `quotient-engine`, `engine_template`, bridges 159/`vmbrW159`/`vmbrRae9e50c8`; no kept-template notes.

## What happened
The teardown is correct in every respect except one: it destroyed the goldens it owned, so the next vyos-smoke deploy rebuilds them.

## Findings
- [engine] Capture-before-destroy works on a89c0fa (contrast run-82d23a2d/run-9775f77a where `/var/lib/tlaloc` was missing first) — the difference is scrim-one vs vyos, i.e. the red box's state dir survives on some ranges only.
- [engine] Full template destruction here vs retention in run-37e8b5d5/run-6df41139: the choice is per-params and invisible in the destroy's own log until the verification notes appear.
- [engine] The 1721 collision (scrim-one-light inside vyos-smoke's pre-stop list) recurs a fifth time.

## Loose ends
none

# run-e531eb45 — snap-trial / start (succeeded, rc=0, 2026-11-13 14:23)

**One line:** One of four successful snap-trial starts that afternoon — the second in the 13:41-14:35 cluster, all identical.

## Facts
- engine `prep-snapshot @ 850ae5b`; run.log 1 KB; acts on run-147f9f88's workspace.
- `seed manifest proves 1 box(es) planted`; wipe 1 never-touch path; `POST-WIPE plant integrity: 2/2`.
- `start=200`, `unpause=200`, `tlaloc released on 10.0.0.249` → rc=0.

## What happened
Second of four starts (13:41, 14:23 this, 14:29, 14:35) against one range, interspersed with a failed start (13:49) and a destroy (13:53).

## Findings
- [dashboard] **Five lifecycle actions against one range in 54 minutes, including a destroy between starts**: no serialisation, no state check, no dedupe.
- [engine] Each start re-runs the wipe and re-releases tlaloc; the competition clock's T0 may have moved several times, which would invalidate any score computed across the window.
- [engine] The action itself is robust — 2/2 integrity every time.

## Loose ends
none

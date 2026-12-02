# run-982cbf1a — snap-trial / start (succeeded, rc=0, 2026-11-13 13:41)

**One line:** One of **four** successful `start` runs on the snap-trial range between 13:41 and 14:35 — the clearest duplicate-action evidence in the estate.

## Facts
- engine `prep-snapshot @ c225f0c`; run.log 1 KB; acts on run-e7e5e1bf's workspace.
- `seed manifest proves 1 box(es) planted`; wipe: 1 never-touch path, web01 cleaned; `POST-WIPE plant integrity: 2/2`.
- Exit: `start=200`, `unpause=200`, `tlaloc released on 10.0.0.249` → rc=0.

## What happened
Four starts against one range in 54 minutes (13:41 this, 14:29 run-8d4f0dfc, 14:35 run-399305a8, plus 13:42's failed redeploy run-33d0ae39). Each re-ran the wipe and the clock start.

## Findings
- [dashboard] **No idempotency or lock on `start`**: four accepted submissions for an irreversible clock-start action. The engine's locks cover deploy/vmid collisions, not lifecycle actions.
- [engine] Each start re-creates the scoring session state (`start=200`, `unpause=200`) — if T0 is re-anchored, four starts means the competition clock moved three times.
- [engine] The trail wipe + plant-integrity check is cheap and idempotent, which is the only reason four starts did no visible damage.

## Loose ends
Whether T0 moved on each start — the run log prints the HTTP status, not the resulting clock.

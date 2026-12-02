# run-8d4f0dfc — snap-trial / start (succeeded, rc=0, 2026-11-13 14:29)

**One line:** A one-box snap-trial start six minutes before run-399305a8 repeated it — same range, same result, an apparent duplicate submit.

## Facts
- engine `prep-snapshot @ 850ae5b`; run.log 1 KB; acts on run-147f9f88's workspace.
- `seed manifest proves 1 box(es) planted`; wipe: 1 never-touch path, web01 cleaned, `POST-WIPE plant integrity: 2/2`.
- Exit: `start=200`, `unpause=200`, `tlaloc released on 10.0.0.249` → rc=0.

## What happened
This is the same start action as run-399305a8, launched 6 minutes earlier, against the same workspace with the same result. Both succeeded; the second (14:35) re-ran everything.

## Findings
- [dashboard] **No idempotency guard on `start`**: two successful starts six minutes apart on one range — the second re-ran the trail wipe, re-asserted plant integrity and re-released tlaloc. Duplicate submits of an irreversible action are accepted.
- [engine] The action is idempotent in effect (2/2 alive both times), which limits the damage, but a second `start` on a live competition could reset its clock — the log's `start=200` for the second run does not say whether T0 moved.
- [engine] Both runs printed the same guards; nothing in either gives the operator a signal that this action already happened.

## Loose ends
Whether T0 actually moved on the second start (the competition clock would have restarted) is the question that makes this a defect rather than noise.

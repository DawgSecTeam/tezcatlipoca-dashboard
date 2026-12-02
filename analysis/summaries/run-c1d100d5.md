# run-c1d100d5 — vyos-smoke / scrim (failed, rc=1, 2026-11-24 08:55)

**One line:** The day-0 seed could not plant a C2 channel on the vyos web box; the error says one channel per box and every transport was tried.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 17 KB.
- Exit: `red_stage.py:282 plant_assume_breach` → `RuntimeError: the day-0 seed did not plant a checked-in C2 channel on 192.168.159.2 — the payloads ran but their callbacks never landed — one channel per box, every transport when red.c2_implant_spread is full`.

## What happened
The scrim planted assume-breach on the one vyos web box; payloads executed but no C2 callback landed. The message notes the implant spread policy is saturated ("every transport").

## Findings
- [engine] The message is informative about the **policy** (`every transport when red.c2_implant_spread is full`) but not about the **failure**: which transports, which listener, and whether red01's sliver was reachable.
- [engine] `red.c2_implant_spread is full` implies an earlier stage already consumed the spread budget, so a scrim on a reused range cannot plant even when the box is healthy — the budget is per red01, not per attempt.
- [engine] Same seed-proof failure shape as run-61bc85bc (deploy) and run-d39e998d (4 boxes): the "callbacks never landed" condition is the estate's most common red-side failure and is never diagnosed from the listener side.

## Loose ends
Whether the C2 listener on red01 (10.0.0.246) was up at 08:55; the redeploy 17 minutes earlier reconciled listeners, so probably yes.

# run-84dc4cf9 — scrim-one-light / start (succeeded, rc=0, 2026-11-23 18:26)

**One line:** A clean 2-box scrim-one-light start: 16/16 plants survived the wipe, 4 injects anchored at T0, clock and scoring up, tlaloc released.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 5 KB; acts on run-c70db885's workspace.
- Trail wipe: win02 (192.168.153.3), web01 (.4), db01 (.6) cleaned; `POST-WIPE plant integrity: 16/16`.
- Injects: 4 created (`Code Silver declared…`, `Draft the patient-data breach notification`, `Linux privilege-escalation audit`, `Executive incident summary`) all 201.
- Exit: `start=200`, `unpause=200`, `tlaloc loop released on red01 (10.0.0.245)`, `Competition live at http://10.0.0.254` → rc=0.

## What happened
Identical to run-345a1fe7 five days earlier on the same range family: the start path is stable and every guard passes.

## Findings
- [engine] Positive control; 16/16 integrity after a three-box wipe is the best version of the anti-wipe guard in the estate.
- [comp:scrim-one-light] The inject set is the same four every time, so a blue team that never submits (metrics: 0 injects in most recent runs) sees an unchanging paperwork layer.
- [engine] The start action prints the scoreboard URL and inject list only on success; a failed start (e.g. run-7b0a0ed4's model-not-served) prints neither, so the operator cannot tell how far it got.

## Loose ends
none

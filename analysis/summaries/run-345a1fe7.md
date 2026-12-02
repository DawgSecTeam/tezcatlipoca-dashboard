# run-345a1fe7 — scrim-one-light / start (succeeded, rc=0, 2026-11-18 02:29)

**One line:** Clean start of a 2-team scrim-one-light range: 4 boxes wiped with all 16 plants intact, 4 injects anchored at T0, clock started, scoring unpaused, tlaloc released.

## Facts
- engine `prep-snapshot @ dcd5c9a`; run.log 5 KB; no `comp/` copy (acts on run-c70db885's workspace).
- Trail wipe: win02 (192.168.153.3), web01 (192.168.153.4), db01 (192.168.153.6) cleaned; `POST-WIPE plant integrity: 16/16 planted artifact check(s) still alive`.
- Injects: 4 created at T0 (`Code Silver declared…`, `Draft the patient-data breach notification`, `Linux privilege-escalation audit`, `Executive incident summary`) — all HTTP 201.
- Exit: `start=200`, `engine unpause=200`, `tlaloc loop released on red01 (10.0.0.245)` → `[dashboard] succeeded rc=0`.

## What happened
The full release sequence for a prepared range, with the inject windows anchored to the moment of start rather than the deploy. Nothing failed; the only unusual note is that the team1/trail-wipe set covers 4 boxes while the log prints 3 wipe lines plus a scp.

## Findings
- [engine] Positive control: 16/16 plant integrity after a multi-box wipe is the strongest version of this guard seen in the estate, and it passed.
- [comp:scrim-one-light] The four injects are the only paperwork layer this competition has; with 0 submissions in most scrims (metrics table), their windows open at T0 and are unrecoverable by a blue team that loses its first cycle (see run-4b0989f2).
- [engine] The start log does not print the competition scoreboard URL the way `redeploy`/`start` on other comps do (`Competition live at http://10.0.0.254` appears, good) — consistent, no defect.

## Loose ends
none

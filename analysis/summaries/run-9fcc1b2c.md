# run-9fcc1b2c — cde-2026 / resume_deploy (cancelled, rc=-15, 2026-11-13 09:58)

**One line:** A sixth cancelled cde-2026 resume, stopped mid-red-planting after `tlaloc: seed manifest proves 1 box(es) planted`.

## Facts
- engine `main @ 4724428`; run.log 3 KB.
- Resume markers honoured through AD/DC/ftp01/credlist; red planting `red01 adopting vmid 1661`, `c2 60G -> 58G`, `sliver reusing 60 frozen payload(s)`, `tlaloc seeded`.
- Last line: `tlaloc: seed manifest proves 1 box(es) planted` → `[dashboard] cancelled rc=-15`.

## What happened
The sixth attempt in the 03:41-13:12 window against `run-4f8dce5f/comp`, cancelled even earlier than run-8e226a60 (before c3rberus bootstrap).

## Findings
- [engine] Six resumes, one range, five hours: the operator/caller kept retrying a phase-7 wall. The run records carry no "attempt N" marker, so a reader cannot see the loop without listing all runs.
- [engine] `tlaloc: seed manifest proves 1 box(es) planted` appears before c3rberus in every attempt — the seed is fast and reliable; c3rberus is the wall.
- [dashboard] Six rc=-15 records with empty `error`; a cancel is indistinguishable from a crash in the API.

## Loose ends
none

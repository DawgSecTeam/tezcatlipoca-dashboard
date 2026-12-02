# run-da75e935 — cde-2026 / resume_deploy (cancelled, rc=-15, 2026-11-13 07:25)

**One line:** A seventh cancelled cde-2026 resume, stopped inside red planting right after `c2: red01 disk 60G -> 58G`.

## Facts
- engine `main @ 37dca03`; run.log 3 KB.
- Resume markers honoured (AD, DC, ftp01, credlist); `red01 adopting vmid 1661`, `c2 red01 disk 60G -> 58G (target 60G)`.
- Exit: `[dashboard] cancelled rc=-15`.

## What happened
The cancel landed mid-red-plant, one step past the disk resize. Seven cancels against one workspace in 24 hours.

## Findings
- [engine] **`c2: red01 disk 60G -> 58G (target 60G)` is an odd, repeated operation**: every attempt resizes the red01 disk downward and the message implies a target it does not reach in that step. Seven runs printed it; none explains why the disk must shrink.
- [engine] Cancels land inside red planting in 5 of 7 cases (this at disk resize, run-8e226a60 at bootstrap, run-9fcc1b2c at seed, run-666952e9/run-702607be at build-all-iocs, run-54d28d56 at bootstrap) — phase 7's red section is where the wall clock goes.
- [dashboard] rc=-15 again with no reason.

## Loose ends
none

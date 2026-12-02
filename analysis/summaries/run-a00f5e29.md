# run-a00f5e29 — cde-2026 / resume_deploy (cancelled, rc=-15, 2026-11-13 03:47)

**One line:** The first of the six cde-2026 resume attempts, cancelled in phase 7 after phases 2-6 were all skipped by resume markers.

## Facts
- engine `main @ aade3c3`; run.log 2 KB.
- `[2/8] Skipped (resume) — not re-creating the engine.` `[3/8]`-`[6/8] Skipped (resume).` → `[7/8] Configuring Windows AD domains … final disruption/boot-hostile pass`.
- AD/DC/ftp01/credlist resume markers all honoured.
- Exit: `[dashboard] cancelled rc=-15` before red planting printed anything.

## What happened
A textbook resume: five phases skipped correctly, phase 7 entered, then cancelled during AD work.

## Findings
- [engine] The `[N/8] Skipped (resume)` lines are the clearest phase accounting in the estate — a resume reader can see exactly what was skipped. Worth printing on every resume, not just when phases are skipped.
- [engine] Phase 7 does AD domains, disruption/boot-hostile pass **and** red planting in one phase; the six cancels all landed inside it, so "phase 7" is both the longest and the least interruptible step.
- [dashboard] rc=-15 with no error; the phase-7 stop point is only inferable from the log's last line.

## Loose ends
none

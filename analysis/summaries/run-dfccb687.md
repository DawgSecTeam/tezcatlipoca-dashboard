# run-dfccb687 — cde-2026 / resume_deploy (cancelled, rc=-15, 2026-11-13 12:23)

**One line:** An eighth cancelled resume — through the AD/credlist markers, into red planting, cancelled before c2's engine config line.

## Facts
- engine `main @ 28042f3`; run.log 3 KB.
- Resume markers honoured; `red01 adopting vmid 1661`, `c2 red01 disk 60G -> 58G`, `c2 engine: sliver …` then nothing more.
- Exit: `[dashboard] cancelled rc=-15`.

## What happened
Same wall, earlier stop point than run-da75e935 (which reached the sliver line).

## Findings
- [engine] Eight cancels, one workspace, one day — the pattern is a human (or supervisor) giving up during phase 7's red section, not a code path failing on its own.
- [engine] The last printed line is always inside the C2 block, so the operator's window of "is this hung?" is the c2/sliver stage; that stage prints no progress between `disk 60G -> 58G` and `sliver: ok`.
- [dashboard] rc=-15 with empty error, eighth time.

## Loose ends
none

# run-c5625d98-run7 — (no db row) / leftover scrim dir (2026-11-19 15:14)

**One line:** A second orphan scrim-key dir (`blue-team2/` only, 4 KB) for a key whose full evidence set sits in the competition workspace.

## Facts
- DB: no row. Contents: `blue-team2/` only, mtime 2026-11-19 15:14.
- Full set: `scrim-one-light/.automated-tests/run-c5625d98-run7` (batch A: run-28f7f34e, `NOT READY` 9/12).

## What happened
Same hygiene artifact as run-c5625d98-run5, one day later.

## Findings
- [dashboard] The pattern (a `blue-teamN/` dir created at the runs root for some scrims) is reproducible and tied to the scrim harness's blue-workdir creation step, not to the queue.
- [harness] 4 KB, no value; archive it with the rest.

## Loose ends
none

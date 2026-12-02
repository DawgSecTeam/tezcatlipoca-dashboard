# run-c5625d98-run5 — (no db row) / leftover scrim dir (2026-11-18 08:47)

**One line:** An orphan directory holding only `blue-team2/`: no run.log, no DB row, no evidence — the remains of a scrim key that exists in full elsewhere.

## Facts
- DB: no row. Contents: `blue-team2/` only, 4 KB, mtime 2026-11-18 08:47.
- The key `run-c5625d98-run5` appears as a full evidence set under `scrim-one-light/.automated-tests/` (batch A: run-ba0da6a0) with a `NOT READY` verdict.

## What happened
Relevant only as estate hygiene: the queue wrote a scrim-keyed dir at the runs root while the real evidence landed in the workspace's `.automated-tests`.

## Findings
- [dashboard] Fourth orphan at the runs root (with `manual-flash`, `run-808cfc2c-run2`, `run-c5625d98-run7`) — the inventory has no notion of these and the archive can take them as-is.
- [harness] `blue-team2/` alone implies the blue workdir was created before the harness dir was; the real run's blue-team2 lives in the workspace copy.

## Loose ends
Whether `blue-team2/` here contains anything the workspace copy lacks (it does not at 4 KB).

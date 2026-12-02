# run-808cfc2c-run2 — (no db row) / leftover scrim dir (2026-11-18 00:15)

**One line:** Not a queue run — an orphan directory holding only `red-c3rberus/`; there is no `run.log`, no DB row and no `comp/`, so nothing about the attempt is recorded.

## Facts
- DB: no row for `run-808cfc2c-run2` (4 of 247 dirs are like this).
- Contents: a single `red-c3rberus/` subdir, 8 KB total, mtime 2026-11-18 00:15.
- No `run.log`, no `comp/`, no evidence tree, no `test.json`.

## What happened
Something wrote a scrim-keyed directory named `run-808cfc2c-run2` into the runs root and left only the c3rberus subdir. The same scrim key appears in the competitions repo as a full evidence set (`cde-2026/.automated-tests/run-808cfc2c-run2` in batch A's run-be6e9f6f), so this is the remains of that run's staging rather than an independent attempt.

## Findings
- [dashboard] The runs root accumulates directories the queue does not know about (`manual-flash`, this, `run-c5625d98-run5`, `run-c5625d98-run7`); the inventory has no `orphan` state and the board silently ignores them.
- [engine] A scrim's staging dir was created **at the runs root** rather than under `comp/.automated-tests/` — a path bug in whatever wrote it, or a manual `cp`.
- [harness] `red-c3rberus/` alone suggests staging died before the harness wrote `test.json`; no verdict exists for this attempt.

## Loose ends
Is `red-c3rberus/` worth keeping? It is 8 KB and unreadable as evidence; the archive can take it without loss.

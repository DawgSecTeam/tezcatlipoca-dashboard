# run-33d0ae39 — snap-trial / redeploy (failed, rc=1, 2026-11-13 13:42)

**One line:** A redeploy of a one-team range was submitted with `--teams 2` and the engine refused it instantly: `no team matches '2'`.

## Facts
- engine `prep-snapshot @ c225f0c`; run.log 0 KB (293 bytes); no workspace.
- Command: `redeploy-competition.py --comp-dir …/run-e7e5e1bf/comp --yes --mode prepared --teams 2`.
- Exit: `ERROR: no team matches '2'. This competition has: team1 (identifier 151)` → `[dashboard] failed rc=1`.

## What happened
The queue forwarded a `teams` value of 2 that no longer matched the competition's one-team shape. The engine's team resolver caught it before touching infrastructure, and the run ended in under a second.

## Findings
- [dashboard] The submitting caller passed `teams: 2` for a 1-team competition; nothing validates the requested team count against the competition definition at submit time, so a bad request costs a run record instead of an API refusal (the README's `submit` refuses on collisions, not on shape).
- [engine] The refusal itself is good: fast, names the valid team and its identifier.
- [dashboard] The empty-ish `run.log` (293 bytes) is the entire artifact — no stage events, so the board shows a one-line failed run.

## Loose ends
Which caller (MCP tool, UI, or a script) sent `teams: 2` is not recorded in the run params shown here.

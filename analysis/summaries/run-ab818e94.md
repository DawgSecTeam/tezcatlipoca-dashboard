# run-ab818e94 — scrim-one-light / scrim (failed, rc=1, 2026-11-18 02:34)

**One line:** Pre-T0 scoreboard refused the event with three pins down — `team1:db01-sql`, `team1:win02-ftp`, `team2:win02-ftp` — a range reused after an earlier attempt.

## Facts
- engine `prep-snapshot @ dcd5c9a`; run.log 25 KB.
- Exit: `scrim/cli.py:218 stage_red` → `red_stage.py:297/79` → `RuntimeError: the pre-T0 scoreboard is not green — … 3 scored pin(s) DOWN: team1:db01-sql, team1:win02-ftp, team2:win02-ftp. … reset the range (destroy+redeploy) rather than reusing a run's corpse.` → rc=1.

## What happened
The range had three services down before T0, and the harness refused. 20 minutes earlier run-883cc198 (same rev) refused on misconfig; both are reuse-of-a-dirty-range symptoms.

## Findings
- [engine] `team1:win02-ftp` and `team2:win02-ftp` — the same box role down on both teams — points at the win02 golden/service definition rather than at a red takedown (same pair pattern as run-46f88c2d's `team2:ftp01-ftp`).
- [engine] The refusal fires **after** `stage_red` (red_state.rs staged, red plants already deployed), so a range can be refused for dirt that red's own staging or a prior attempt caused; the message cannot distinguish.
- [engine] Third use of the "reset rather than reusing a run's corpse" wording — the harness has a strong opinion about reuse, and the estate keeps reusing anyway (11 scrims on one workspace).

## Loose ends
Whether the three pins were down before red staging; the log's scoreboard read is single-time-point.

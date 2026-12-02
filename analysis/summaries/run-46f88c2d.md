# run-46f88c2d — cde-2026 / scrim (failed, rc=1, 2026-11-17 22:17)

**One line:** The pre-T0 scoreboard check refused the event because 4 scored pins were already down — and said so in the most direct language in the estate: "reset the range rather than reusing a run's corpse."

## Facts
- engine `main @ 7eb3231`; run.log 23 KB.
- Verify: `red_teams PASS red01 reached all 2 teams`, `injects PASS`, `round_loop PASS loop advancing`, `plant_coverage PASS`, `domains PASS`, but `services FAIL some DOWN/unscored (query ok). 4 scored pin(s) DOWN: team1:ad01-ldap, team1:db01-sql, team1:ftp01-ftp, team2:ftp01-ftp` → `RESULT: FAIL`.
- Exit: `red_stage.stage_red` → `verify_red_reaches_teams` (red_stage.py:79) → `RuntimeError: the pre-T0 scoreboard is not green … reset the range (destroy+redeploy) rather than reusing a run's corpse.` → rc=1.

## What happened
Red was staged successfully and could reach both teams; the event was refused because four pins were down before T0. The run log does not say whether red had already touched them (it stages red before verifying), so the range may have been refused because of its own red staging.

## Findings
- [engine] **Order-of-operations risk**: `stage_red` runs before `verify_red_reaches_teams`, and the scoreboard check that refuses the event happens after red has been staged. A red staging action that downs a pin would make the event refuse itself. The message blames "reusing a run's corpse" without ruling this out.
- [engine] The refusal message is the best diagnostic in the estate (names pins, names the remedy) — worth keeping as the model for other failures.
- [harness] 4 pins down at T0 includes `team2:ftp01-ftp`, so the same box type failed on both teams — a golden/config problem rather than a one-box flake.

## Loose ends
Whether red's staging caused the four downs: the log has no timestamped comparison between pre-red and post-red scoreboards.

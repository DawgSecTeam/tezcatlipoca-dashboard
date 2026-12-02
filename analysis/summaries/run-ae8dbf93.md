# run-ae8dbf93 — cde-2026 / scrim (failed, rc=1, 2026-11-24 04:44)

**One line:** The 04:44 sibling of run-46f88c2d's refusal: three team2 pins down before T0 (`db01-sql`, `ftp01-ftp`, `ftp01-smb`).

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 19 KB.
- Exit: `red_stage.py:297/79` → `RuntimeError: the pre-T0 scoreboard is not green — … 3 scored pin(s) DOWN: team2:db01-sql, team2:ftp01-ftp, team2:ftp01-smb. … reset the range (destroy+redeploy) rather than reusing a run's corpse.` → rc=1.

## What happened
Same refusal as run-46f88c2d but concentrated on team2 only, one week later, on a different rev. The estate's CDE scrims fail at T0 more often than they run.

## Findings
- [engine] **The three-down set is team2-only** — so this is not a random mixture: one team's boxes were left broken by the previous attempt. A per-team reset (`--teams-only`) would have fixed it; the message only offers destroy+redeploy.
- [engine] `ftp01-ftp` and `ftp01-smb` both down on ftp01 suggests the whole box is down rather than two services.
- [engine] Combined with run-ab818e94 (win02-ftp on both teams) and run-46f88c2d (4 pins), three of the last five CDE scrim attempts died at T0 on pre-existing damage.

## Loose ends
Which run left team2 broken — the workspace is shared, so the previous attempt is discoverable from the run list but not named here.

# run-ba0da6a0 — scrim-one-light / scrim (succeeded, rc=0, 2026-11-18 08:16)

**One line:** Second attempt (run5) on the *same range* as run-9add3df5 (run4, deploy workspace run-4e8b3eca, engine rev 7c56103): 2 teams, 120 min, litellm `k2`; red's sweep stalled into two ~50-min silences and blue's scoreboard restores proved partly illusory — NOT READY, score 5, 7 gates passed / 5 failed.

## Facts
- `--teams 2 --duration-min 120 --cycle-timeout 900`, red+blue `k2 @ https://litellm.dawgsec.com/v1`, one shared lock (`run.log:2`); endpoint `https://10.0.0.150:8006`, engine `10.0.0.254`, segs 152/153, red01 `10.0.0.245`; seeded 6/6 boxes (`run.log:159`).
- T0 08:25:10, capture 10:24:50; verdict `NOT READY` score 5 = restorations 4 + injects 1 (`test.json`, `INTERACTION.md`).
- Gates: takedowns 6 PASS, min_team_takedowns 3 PASS, **restore_reactions 0 FAIL**, tactics 8 PASS, win footholds 2 PASS, max_down 3 PASS, **stalls 2 FAIL**; cycles_rc0 3 PASS, restorations 4 PASS, **injects 1/≥2 FAIL**, **notebook 8/≥10 FAIL**, **timeouts 6/≤2 FAIL**.
- Team balance: takedowns 3/3 (INTERACTION §Red); impacts 4/6 tilted to team2 (RED-TEAM.md §Pressure) — pressure reasonably even, both teams hit at T+0.
- Red stalls: T+12→T+62 and T+62→T+109 — silent 97 of 120 min; actions 24 ok / 37 failed (`INTERACTION.md §Red`).
- Cycles: team1 rc=0 ×1 (+4 cap-timeouts, +1 window-cut); team2 rc=0 ×2 (+2 cap-timeouts, +1 window-cut) — run.log lines 498–1794; `cycles/` dirs hold only the rc=0 logs plus partial-timeout tails.
- Exit: window-cut both teams' last cycles → flush 226+ files → `succeeded rc=0`.

## What happened
Red took all six services by T+8, then produced almost nothing while blue's scoreboard showed 4 restores (T+11–T+31) — red never re-killed. team2 blue completed two good cycles early (T+5, T+26) then the lock/cap grind ate everything: 8 of 11 started cycles ended in cap- or window-timeouts. team1's notebook logged a decisive observation: ftpsvc "Running locally (watchdog restore) but scorer pin still DOWN" (`BLUE-TEAM.md:21`, ~T+59) — the win02-ftp "restores" red saw and the ping-pong down-since timestamps are scoreboard/healthcheck disagreement, not tug-of-war. Final board: team1 4/1 up, team2 2/3 down incl. db01-ssh that neither side's takedown list names.

## Findings
- [tlaloc] Two 47–50 min stall windows with 37 failed actions in the same span mirror run-9add3df5's rotate/precondition retry loop on the same range 2.5 h earlier (see that file's findings) — the loop state (world.json at /var/lib/tlaloc) was **reseeded but the failure pattern recurred on both attempts**, so it is a tlaloc planner defect, not one-box flake. Journal grep `ERROR|Traceback|refus|degrad` = 1 hit (body not read, lead effort cap).
- [harness] Red's `blue_restore` events and blue's real restores can't be told apart from flapping: win02-ftp flip-flops with no red re-kill and blue's own account says the service was UP while the pin read DOWN (`BLUE-TEAM.md:21`; `INTERACTION.md §Blue interaction` vs final "win02-ftp still DOWN"). The restore-reactions gate is unfairable while scorer healthcheck and watchdog disagree.
- [harness] `db01-ssh DOWN` on team2's final board (`INTERACTION.md §Final scores`) appears in no takedown, no restore event, and ssh is "never a target" per gates doc — an unattributed DOWN state that will poison down-minute totals (team2's 251 min).
- [engine] Shared-endpoint serialisation again: 6 cap-timeouts + 2 window-cuts vs 3 rc=0; the run5 launch did not print run4's "2 teams share … gives each ~60 min" warning line (`run.log` grep: absent vs run-9add3df5 `run.log:318`) — the advisory fires only sometimes.
- [tlaloc] Persistence bloat: 20 live artifacts / 0 dead on a 120-min scrim, and the win02 implant_channel **restore** entry is a single ~30-clause command (`RED-TEAM.md §Restore table`) — same cmd.exe length cliff tlaloc already fails timestomp on (run-9add3df5); a failed teardown-undo here would leak implants into the kept-up range.
- [harness] "cycles rc=0: 3 of 3 logged" again mislabels the denominator (11 cycles actually started: 3 rc0 + 6 cap + 2 window) — identical wording defect as run4 (`INTERACTION.md §Blue`).
- [dashboard] none notable. Cross-ref: this and run-9add3df5 are attempts run4/run5 of deploy range `run-4e8b3eca` (test-key root `run-c5625d98`).
- Deep read note: per lead's effort cap, `events.jsonl`, `world.json`, `restore-table.json`, journal body and cycle outputs were not read.

## Loose ends
- Whether team2's `db01-ssh` DOWN is the lockout effect (RED-TEAM.md tactics list includes `lockout`; account-level lockout can read as ssh DOWN at the scorer) — the events trail would settle it; not read here.
- run4 had `stalls=1` on this same range, run5 `stalls=2`: did the leftover state (red01 kept up, `--skip-deploy`) carry the stalled planner's memory between attempts? Seed reported 6/6 fresh.

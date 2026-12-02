# run-9add3df5 — scrim-one-light / scrim (succeeded, rc=0, 2026-11-18 05:35)

**One line:** 2-team, 120-min scrim on run-4e8b3eca's kept-up range; real tug-of-war (interaction 11) but red stalled 49 min mid-window and never re-killed a restore — verdict NOT READY, 9 gates passed / 3 failed.

## Facts
- engine `origin/prep-snapshot @ 7c56103eba37`, endpoint `https://10.0.0.150:8006` node `proxmox`; boxes win02/web01/db01 ×2 teams; engine `10.0.0.254`, segs 152/153 (`test.json`, `run.log:8`).
- LLM `k2 @ https://litellm.dawgset… (litellm.dawgsec.com)/v1`, both teams sharing one endpoint/lock — launch line says `--cycle-timeout 900` but announces `TEZ_CYCLE_TIMEOUT=1500s … gives each ~60 min` (`run.log:2` vs `run.log:318`).
- T0 05:46, capture 07:44 (`run.log:358`, tail).
- Verdict NOT READY, score 11: restorations 4 + injects 4 + eradication 3, restore-reactions 0 (`test.json`, `INTERACTION.md §Verdict`).
- Gates: red takedowns 6 (PASS), min_team_takedowns 3 PASS, restore_reactions 0/≥3 **FAIL**, tactics 8 PASS, windows_footholds 2 PASS, max_simultaneous_down 3 PASS, **stalls 1 ≠0 FAIL**; blue cycles_rc0 6 PASS, restorations 4 PASS, injects 4 PASS, notebook 25 PASS, **timeouts 5 >2 FAIL**.
- Team balance: takedowns 3/3, impacts 5/4, restorations 2/2 — pressure was **balanced** across teams (`INTERACTION.md §Red/§Blue`).
- Cycles: team1 4 rc=0 + 2 cap-timeouts; team2 2 rc=0 + 3 cap-timeouts + 1 window-cut (`run.log` lines 358–1809; `blue-teamN/cycles/` listings).

## What happened
Red swept all 6 services by T+10 (both teams hit at T+0), then blue restored 4 times (win02-ftp T+5/T+9, web01-http T+14/T+30) and red **never re-killed** — restore_reactions 0. Red's journal shows CLEF decisions with `low_confidence` (42) and repeated `rotate_credlist` failures on team1 win02 ("lead does not exist…", then precondition-blocked retries every ~4 min 11:05→11:51) during the T+14→T+63 stall window. Socket resets ×11 in the journal coincide with box reboots/teardown. Blue did real work despite the shared lock: 6 rc=0 cycles, 25 notebook entries, 4 injects; 5 cycles were cut at the cap, which is what the timeouts gate failed.

## Findings
- [tlaloc] rotate_credlist targeted a user `lead` that does not exist on win02 (team1), and after two failures tlaloc's precondition refused further attempts but the planner **kept selecting the blocked action every cycle for ~50 min** — a self-inflicted contribution to the stall FAIL (`evidence/red/tlaloc-journal.log` final stats; events sampling before the effort-tier stop). The precondition message says "inspect the box instead" but nothing forces re-planning.
- [tlaloc] `persist timestomp` fails on Windows with `rc=1: The command line is too long` on both teams' win02 (`events.jsonl` failures sampled before tiering; 3 occurrences) — payload exceeds cmd.exe length limit.
- [tlaloc] restore-reactions 0 despite 4 observed `blue_restores`: after the T+0 sweep red's picks (lockout/block/recon per RED-TEAM.md pressure table) never prioritized re-killing restored services — the tug-of-war half of the gate stayed green-by-accident only.
- [engine] stall T+14→T+63 (49 min) PASSes the "no new action" rule with 0 failed-elsewhere actions in between? — 24 ok / 36-37 failed per INTERACTION shows the ok-stream genuinely gapped; worth checking pacing's idle-time behavior at minute 15 of a 120-min event (`INTERACTION.md §Red`).
- [harness] cycle-timeout inconsistency: CLI `--cycle-timeout 900` vs announced `TEZ_CYCLE_TIMEOUT=1500s` (`run.log:2` vs `:318`); whichever is authoritative, 5 of 12 cycles hit the cap — the shared-endpoint serialisation warning in the launch line predicted exactly this (`run.log:318`).
- [harness] `INTERACTION.md §Blue` says "cycles rc=0: 6 of 6 logged" while the same line reports 5 cap-timeouts + 1 window-cut (12 cycles total) — the "of N logged" denominator is wrong/confusing (`INTERACTION.md:37`).
- [dashboard] none notable beyond the usual succeeded-rc0-despite-NOT-READY-verdict framing.
- Deep read note: events.jsonl/world.json/restore-table/cycle outputs were **not** fully read (lead effort cap); blue cycle contents beyond ls were skipped.

## Loose ends
- Whether the 5 cap-timeouts were queue-waits behind the shared lock or genuinely long cycles — would need `cycles/*.log` timing (skipped by tier).
- `restores: 31` vs `blue_restores: 4` in the journal summary — 27 non-blue restores (health-check auto-restarts?) unattributed anywhere.

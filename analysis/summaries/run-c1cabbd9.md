# run-c1cabbd9 — cde-2026 / scrim (failed, rc=1, 2026-11-13 15:26 EST)

**One line:** 120-min 2-team CDE-2026 scrim that scored GREEN (127, all gates) yet the driver exited rc=1 because the red-operator (c3rberus) worker thread died mid-event on an uncaught CycleTimeout — every one of its 6 cycles had already returned rc=1.

## Facts
- engine `origin/main @ aa425b4952fb` (run.log:1; test.json §created_by, worktree `run-c1cabbd9/engine`, dirty=false); endpoint `https://10.0.0.150:8006`, node proxmox; teams 2 (`.127`/`.128`), boxes ad01/ftp01/web01/db01; red01 10.0.0.247 vmid 1661.
- `--skip-deploy --duration-min 120 --red-model qwen3.8-flash-next-alt --blue-model qwen3.8-flash-next --cycle-timeout 900 --blue-watchdog --keep-templates` over run-4f8dce5f's deploy; both blue lanes on one litellm endpoint (run.log:2,220,226).
- Phases (test.json/run.json): verify 15:26:30 → blues/red 15:28:15 → event T0 16:01:39 → capture 18:01:39 → teardown; second attempt of range run-9b5c556a (key `-run2`).
- Exit path: `[17:33:39] ERROR: worker thread 'red-operator' DIED at T+92min — whatever it was supervising is now unattended`; `FAILED: worker thread(s) stopped or hung during the event: red-operator …treat the evidence as partial`; `[dashboard] failed rc=1` (run.log:1735,2505-2507).
- Verdict GREEN score 127, gates 12/0 → table lists 11 rows (no `min_team_takedowns` row at this rev; run-be6e9f6f four days later has it). Red: takedowns 69, restore_reactions 64, tactics 6, footholds 4, stalls 0, max_simultaneous_down 6. Blue: cycles rc=0 18/18 (team1 10, team2 8), timeouts-at-cap 1, window_cuts 1, restorations 46 (29/17), injects 2, notebook 81, TTR≤15 43/46 (INTERACTION.md §Gates).

## What happened
tlaloc worked the whole window: 4-box sweep at T+4 (team2) / T+9 (team1), a stop_mask re-kill cadence ~every 4-5 min against web01-http/db01-sql/ad01-ldap/ftp01-ftp (58 of 69), and stop_rename_config endgame at T+107+ — watchdog.log shows 46 harness restores, and blue_restore events (70) outnumber blue-agent restorations, so much of the tug-of-war was red-vs-watchdog. Blue both teams were real: team1 wrote a detailed first-person REPORT.md (credential abuse + binary-rename + config-break diagnosis, 18 EVICTED lines across teams); team1 total down 280 min but ad01 never regained. Meanwhile the separate red-c3rberus opencode lane failed every cycle (rc=1 at T+4/16/28/40/52/64) and at T+92 an uncaught CycleTimeout in its feed loop killed the thread → driver marked the run failed even though the event itself was GREEN. Deep reads (events.jsonl, world.json, journal bodies, cycle logs) skipped per lead directive.

## Findings
- [engine] Uncaught `CycleTimeout` in `scrim/red_c3rberus.py:189 red_feed_loop` (via `blue_agent.py:424/236`) crashed the red-operator thread at T+92 and flipped a verdict-GREEN run to rc=1 FAILED (run.log:1702-1719 traceback). A supervising lane dying should not redecide the run; or the exception must be caught like the blue lanes' timeouts are.
- [engine] red-c3rberus cycles returned rc=1 six times from T+4 with zero successful cycles (run.log:294-1274) — the operator lane was broken all event while `test.json` still books red as present; nothing gated on it until it died.
- [harness] Launch line announced `TEZ_CYCLE_TIMEOUT=1500s` (run.log:226) but the actual subprocess cap was 900 s (traceback "timed out after 900 seconds"; `--cycle-timeout 900`, run.log:2) — the announcement contradicts the enforced budget.
- [tlaloc] Red's own report is self-contradictory: "Impacts recorded: 0 (none) / Blue restores seen: 0 / event clock 759.0 min" while its restore table and INTERACTION book 69 takedowns + 70 restores in a 120-min run (RED-TEAM.md §Pressure/head). 759 min ≈ 12.6 h — red's clock/aggregation is wrong across re-attempts, not just stale.
- [tlaloc] "initial access: 0 technique(s)" (INTERACTION.md §Red) vs blue team1's evidence of SSH/SMB credential abuse as "their primary entry vector all event" + beacons owned by user blueteam (BLUE-TEAM.md §1.1,§2 T+100) — red books no initial-access technique while operating through one.
- [tlaloc] tlaloc-journal.log carries 12 lines matching `ERROR|Traceback|refus|degrad` (grep -c on evidence/red/tlaloc-journal.log) — body not read per directive; worth a follow-up.
- [engine] Same `run_tree() got an unexpected keyword argument 'capture_output'` red-state-pull failure as run-be6e9f6f (run.log:2207,2224) plus "red verdict capture failed (RuntimeError: pulling red01's state failed…)" (run.log:2226) — persistent across revs aa425b4→e8eecb7.
- [harness] c3rberus stage warned "tolerating per-IOC stragglers (re-deploy via …/redeploy during the event)" (run.log:170) — pre-existing IOC rows carried into attempt 2 of the range.
- [dashboard] Launch warned another range RUNNING on proxmox (run-c0f795c7, run-e0309a7d) (run.log:7); dashboard shows state=failed rc=1 while the evidence verdict is GREEN 127 — verdict vs exit-code divergence is exactly this run's headline.
- [comp:cde-2026] team1's ad01 stayed 3-pins-down "from ~T+9 for the whole event" after an Administrator-password change (BLUE-TEAM.md §1) — a single early credential rotation silently costs a team 280 down-minutes; nothing in the gates caught per-team collapse (no balance gate at this rev).

## Loose ends
- Why all 6 red-c3rberus cycles rc=1 (staged at `qwen3.8-flash-next-alt @ litellm → https://10.0.0.247:3000`, run.log:220 — odd redirect): would need its cycles/logs, skipped per directive.
- The "759.0 min" event clock: prior-attempt carry-over vs tlaloc clock bug — events.jsonl read skipped per directive.
- max_simultaneous_down 6 vs pacing end cap 4 (run.json §pacing) — whether pacing is advisory or enforced at this rev is unproven here.

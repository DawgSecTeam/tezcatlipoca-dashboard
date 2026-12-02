# run-be6e9f6f — cde-2026 / scrim (succeeded, rc=0, 2026-11-17 23:09 EST)

**One line:** 90-min 2-team CDE-2026 scrim replayed over run-2cd2e47c's deploy (tlaloc=k2 vs two litellm blue agents); mechanically clean end-to-end but verdict NOT READY — blue cycle timeouts failed the only red-flag gate, and red state was inherited from a prior attempt of the same range (run-808cfc2c-run1).

## Facts
- engine `origin/main @ e8eecb7` (run.log:1; test.json §created_by, worktree `run-be6e9f6f/engine`, dirty=false); node proxmox @ `https://10.0.0.150:8006`; teams team1(.127)/team2(.128), engine 10.0.0.251, boxes ad01/ftp01/web01/db01.
- `--skip-deploy --duration-min 90 --cycle-timeout 1200 --blue-watchdog --keep-templates --red-model k2 --blue-model qwen3.8-flash-next --blue2-model qwen3.8-27b` (both litellm) — run.log:2. red01 10.0.0.247 vmid 1661 "adopted … for reconfigure"; c3rberus "adopted live — 215 active rows on 8 boxes (no re-stage, no re-plant)" (run.log:162).
- Phases (test.json): verify 23:10 → blues/red stage 23:11 → event T0 23:13:54 EST (04:13:54Z) → capture 00:43:55 → teardown → DONE 00:48:44. Second attempt of range run-808cfc2c; cross-ref run-808cfc2c-run1.
- Exit path:
  `[00:44:32] WARNING: red state pull failed before the report: TypeError: run_tree() got an unexpected keyword argument 'capture_output'`
  `[00:44:34] artifacts collected: absent=12, failed=0, files=56, ok=44`
  `[dashboard] succeeded rc=0` (run.log:1770-1781, 2066)
- Verdict `NOT READY` score 65, gates 11P/1F (test.json). Red: takedowns 34 (team1 26 / team2 8), restore_reactions 34, distinct_tactics 5, footholds 4, stalls 0, max_simultaneous_down 5. Blue: cycles rc=0 7/7 logged (team1 1 of 5, team2 6 of 8), timeouts-at-cap 4 (FAIL ≤2), window_cuts 2, restorations 24 (17/7), injects 2, notebook 18, TTR ≤15min 19/24 (INTERACTION.md §Gates).

## What happened
tlaloc ran 30 cycles in 90 min with 0 stalls: an early sweep (T+4..+9 five stops), then a long `stop_mask` re-kill loop against team1/db01 mysql (16 kills T+9..T+72) that fed off the harness watchdog, then `stop_rename_config` (binary move + broken my.cnf) T+76..+89, which the watchdog "RESTORED mysql; RESTORED mariadb"-looped every minute T+76-89 (watchdog.log). Blue team1 completed one cycle (T+0) then all four later cycles hit the 1200 s cap (feed.log TIMEOUT lines); team2 ran six rc=0 cycles doing real evictions (fw rules, implants, rogue acct) and timed out only at the window. Neither team's opencode wrote REPORT.md — both are harness reconstructions. A red-c3rberus operator lane (opencode, k2) planted/remediated platform IOCs from T+48. Red's events/journal/state carry over from run-808cfc2c-run1 (run_start 03:06:27Z, bundle "minute 47/total_minutes 120"), so red "started" this attempt already holding 8 footholds; its first three task_channel actions failed on stale callbacks. Launch warning: two other ranges RUNNING on proxmox (run.log:7).

## Findings
- [engine] `run_tree() got an unexpected keyword argument 'capture_output'` broke red state pull twice (before report, before teardown) at e8eecb7 — run.log:1770/1781; report/teardown still proceeded, collection absent=12 (collection.json §summary).
- [tlaloc] pressure_count never crosses theta 0.60 (31 low_confidence events, e.g. events.jsonl 04:22:57Z p=0.376/theta 0.60 → deterministic fallback every cycle; report.md cycles 27-30 "deterministic pick"); escalate_now never fired (p_yes 0.83-0.88 no, e.g. report.md cycle 28) — confidence-gating silently pins behavior to defaults.
- [tlaloc] 3 T0 actions failed `precondition: no live callback for 192.168.12x.x — nothing to task` (events.jsonl 04:13:50Z) — seeded-from-prior-attempt state assumed dead channels; recovered via implant_channel re-establishment.
- [harness] timed-out blue cycles leave no per-cycle log at all — team1 `cycles/` holds only cycle-T+000 + an overwritten `last-timeout.partial.log`; INTERACTION still books the timeout, but post-hoc diagnosis of *where* 1200 s went is impossible (blue-team1/cycles/).
- [harness] REPORT.md "opencode did not write … harness-synthesized" for BOTH teams (BLUE-TEAM.md:1-3; blue-team2/REPORT.md:1-3) — with 6 rc=0 cycles on team2, the report-writing instruction is being reached by no agent; notebook liveliness (18) shows memory discipline is fine.
- [harness] a `--blue-watchdog` restore is booked as a blue restoration: watchdog logged 30 db01 restores (watchdog.log) and team1's db01 re-kill loop is 16 of 34 takedowns + most of restore_reactions 34 — the interaction score (65) is substantially red-vs-harness, not red-vs-blue (INTERACTION.md §Red/§Blue).
- [tlaloc] working re-plant/restore-reaction loop confirmed: team2 traced "blk ldap" re-planted as `tlaloc-ldap` 4 times and correctly named the Linux beacon units as the vector (blue-team2/NOTEBOOK.md §DONE); red's own restore table lists takedown re-arm commands (evidence/red/report.md §Restore table).
- [engine] red evidence is not fenced per attempt: events.jsonl (327 lines) contains run-808cfc2c-run1 events (run_start 03:06Z, plant actions 02:19Z) and tlaloc's journal starts with the previous attempt's systemd run (evidence/red/tlaloc-journal.log:1-5); INTERACTION says "from 223 red events" — filtering unexplained.
- [comp:cde-2026] run.json pacing caps concurrent-down 2/4/6 but gate value max_simultaneous_down hit 5 with 90 min/2 min phase math (INTERACTION gate PASS at ≥4) — pacing cap and observed depth disagree in the endgame.
- [dashboard] launch warning "another tezcatlipoca range is RUNNING on proxmox (run-21930c57…, run-e0309a7d…)" — accepted per design but flagged as node-bounce risk (run.log:7).

## Loose ends
- Why team1's cycles burn the full 1200 s while team2 finishes in ~5-15 min: partial log shows normal tool use, not a hang (blue-team1/cycles/last-timeout.partial.log); model latency (qwen3.8-flash-next) vs shared-litellm queueing can't be separated from this dir.
- final-scoreboard.json carries `Checks: null` — team totals (~7809/8045) exist only in red-c3rberus/REPORT.md; whether the dump is broken or the scorer stopped emitting is unprovable here.
- events.jsonl `run_start` at 04:13:50Z has no `run_end`-adjacent phase reset — unclear whether tlaloc "knows" this is a new attempt vs the adopted 215-row state.

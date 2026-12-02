# run-75b417ef — scrim-one-light / scrim (succeeded, rc=0, 2026-11-17 04:53 EST)

**One line:** 10-min 2-team scrim on a held scrim-one-light range; red restarted its own loop mid-event and only managed 2 restore-reactions while blue's two cycles both died on a broken Windows route → **NOT READY, interaction score 3** (5 gates failed).

## Facts
- engine `origin/prep-snapshot @ 938971018980` (test.json rev `9389710`); endpoint `https://10.0.0.150:8006`, node proxmox; red01 10.0.0.245 (vmid 3460); 2 teams; boxes win02/web01/db01 (5 scored services/team).
- driver `run-agent-scrim.py --comp-dir …/run-4b30bf22/comp --teams 2 --duration-min 10 --cycle-timeout 900 --keep-range --skip-deploy`; red+blue `k2-horizon-7b` @ one shared endpoint `http://10.0.0.143:8082/v1`.
- phases (test.json): verify 04:53:36 → blues 04:56:14 → red 04:56:14 → T0 04:58:53 → capture 05:08:55 → teardown 05:08:55. Wall ~16 min; scored 10.8 min (RED-TEAM.md header).
- exit path (run.log L371-373, L412): `[05:08:54] blue-team1 cycle T+0 TIMED OUT at the event window` / `[05:08:55] blue-team2 cycle T+5 TIMED OUT at the event window` / `blue-team1: REPORT.md synthesized by the harness (501 bytes)` … `[dashboard] succeeded rc=0`.
- verdict `NOT READY`, score 3, gates 6 passed / 5 failed. PASS: takedowns 6/≥6, distinct_tactics 8, windows_footholds 2, max_simultaneous_down 3/≥3, stalls 0, blue timeouts 0. FAIL: red `restore_reactions` 2/≥3; blue `cycles_rc0` 0/≥2, `restorations` 1/≥2, `injects` 0/≥1, `notebook_entries` 0/≥10.
- red: 6 takedowns (team1 T+0 ×3, team2 T+0/T+1 ×3, all `stop_rename_config`), 39 actions ok / **7 failed** (worst of the batch), 7 explicit `blue_restore` events seen, 0 evictions; targets touched 6 of 6.
- blue: team1 restorations 1 (time-to-restore 5 min), down 20 min, max simultaneous 3; team2 restorations 0, down 20 min; window_cuts 2, cap-timeouts 0; 4 injects published / 0 submissions; notebook 0 entries both teams.

## What happened
Pre-T0 verify was noisy: `pins_registered FAIL`, `misconfig FAIL — misconfig did not survive cloning everywhere`, `injects FAIL` (run.log L23-29, L37) — treated as interim and carried on. T0 04:58:53; red took out win02/web01/db01 on both teams in the first minute. Blue restored 7 services across T+1/T+2 and again at T+7, but red only re-killed twice, so the `restore_reactions` gate failed *from red's side* for the first time in this batch. Both blue cycles were cut by the closing window: team1's log shows it reaching `./mybox win02 "echo test12345"` → `Connection closed by UNKNOWN port 65535` repeatedly (with `ping 192.168.152.6` at 100% loss while the engine hop answered), and team2's cycle file is **0 bytes**. Scoreboard at capture: team1 3 up / 2 down, team2 2 up / 3 down.

## Findings
- [tlaloc] tlaloc's systemd unit was **restarted mid-event** — journal shows `Stopping… Stopped… Started tlaloc.service` and `events.jsonl` carries 2 `run_start` records for a 10.8-min window (`evidence/red/tlaloc-journal.log` L3-6 region; `evidence/red/events.jsonl`). Whatever triggered it, red lost state continuity inside the scored clock.
- [tlaloc] 7 failed actions in 10 min (INTERACTION.md §Red) is the batch's high-water mark for red errors, alongside repeated `Socket exception: Connection reset by peer (104)` in the journal (6 occurrences, L7-12). No refusals and no `low_confidence` events — the loop never stalled (gate PASS) but it did thrash.
- [harness] Blue accounting again contradicts itself: red observed **7** `blue_restore` events (INTERACTION.md §Blue interaction) while `§Blue` credits team1 with 1 restoration and team2 with 0, and the `restorations` gate fails 1/≥2. team2's restores are invisible to the scorer — likely the same observer/counter split as run-5e371966.
- [engine] Same Windows/`mybox` breakage: `blue-team1/cycles/last-timeout.partial.log` ends in a loop of `Connection closed by UNKNOWN port 65535` against win02 and a failed ping to 192.168.152.6 — blue could see the engine hop but not the guest, and burned the whole cycle rediscovering it.
- [engine] 2 teams on one endpoint again serialise: team2's cycle only starts at T+5 (run.log L372) and its partial log is 0 bytes, i.e. team2 produced no output at all in 5 minutes (run.log L239 warns "TEZ_CYCLE_TIMEOUT=1500s over 10 min gives each ~5 min").
- [comp:scrim-one-light] Pre-T0 verify reported `misconfig: FAIL — misconfig did not survive cloning everywhere` plus `injects: FAIL` (run.log L28-29); with `--skip-deploy` on a held range this is a stale-estate signal that the run ignored and never re-checked before T0.
- [engine] `max_simultaneous_down` passed at exactly 3 against a `>= 3` floor with 5 scored services — a thin lineup (3 boxes) makes the depth gate near-free (docs/rehearsal-gates.md: the floor is set by the two-standing-services rule).
- [dashboard] rc=0 / `succeeded` on a NOT READY run; verdict only inside `test.json`/`INTERACTION.md`.

## Loose ends
- Cause of the mid-event tlaloc restart (operator start? watchdog? the run.log has no line for it) — not determinable from this dir; the journal timestamps would say if cross-checked against `monitor.log`.
- team2's 0-byte cycle: spawn failure vs. total LLM-lock starvation is indistinguishable from the collected artifacts.
- Deep read skipped per lead's steering: `events.jsonl`, `world.json`, `restore-table.json`, journal bodies and cycle logs were not enumerated beyond the ls/grep quoted above.

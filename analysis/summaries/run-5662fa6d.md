# run-5662fa6d — cde-2026 / scrim (succeeded, rc=0, 2026-11-24 05:45 EST)

**One line:** 8-min, 2-team re-scrim on a held cde-2026 range; tlaloc swept 7 takedowns with 0 stalls, but neither blue team ever completed a cycle (both cut by the event window) → verdict **NO INTERACTION** despite the dashboard logging rc=0.

## Facts
- engine `origin/prep-snapshot @ a89c0faf6d6b` (test.json `created_by.git_rev a89c0fa`); endpoint `https://10.0.0.150:8006`, node proxmox; engine 10.0.0.253; red01 10.0.0.247 (vmid 1661); teams team1=192.168.156, team2=192.168.157; boxes ad01/ftp01/web01/db01 (8 scored services ×2).
- driver: `run-agent-scrim.py --comp-dir …/run-24342034/comp --teams 2 --duration-min 8 --cycle-timeout 900 --keep-range --skip-deploy`; red+blue model `k2-horizon-7b` on the **same** endpoint `http://10.0.0.143:8082/v1`.
- phases (run.json): verify 05:46:01 → blues 05:48:16 → red 05:48:17 → event T0 05:53:45 (t0=1795517579.95) → capture+teardown 06:01:01. Wall 15 min; scored 8.6 min (report.md header).
- scrim key `run-4d86028c-run6` → 6th scrim on range `run-4d86028c` (workspace run-24342034). run.log L7 warns a *different* range (`run-166a1729`, 8 guests) is live on the same node.
- exit path (run.log L378-379, L417):
  `[06:01:00] blue-team1 cycle T+0 TIMED OUT at the event window`
  `[06:01:01] blue-team2 cycle T+5 TIMED OUT at the event window` … `[dashboard] succeeded rc=0`
- gates: 7 passed / 5 failed. red takedowns 7 PASS · min_team 3 PASS · **restore_reactions 0 FAIL** · tactics 8 PASS · windows_footholds 4 PASS · max_simultaneous_down 5 PASS · stalls 0 PASS; blue **cycles_rc0 0 FAIL**, **restorations 0 FAIL**, **injects 0 FAIL**, **notebook_entries 0 FAIL**, timeouts 0 PASS. Verdict text: "blue never engaged … not a red success" (INTERACTION.md §Verdict).
- blue: 2 window_cuts, 0 cap-timeouts; team1 down 19 min, team2 down 10 min; 1 inject published, 0 submissions.

## What happened
Pre-T0 verify reported `pins_registered: FAIL` (9 pins missing) and `RESULT: FAIL`, but the driver treated it as interim and continued (run.log L23, L37-38). Seeding planted 8/8 boxes; the post-seed pass then reported "seed manifest proves 1 box(es) planted" (L227). T0 fired 05:53:45; tlaloc took out web01/ad01/ftp01/db01 on both teams inside T+0–T+1 via `stop_rename_config` and then had nothing to react to — 0 blue restores, so `restore_reactions` could not pass. Blue team1's single cycle spent its life reading scoreboard JSON and the monitor dump, ending at a bare `> build · k2-horizon-7b` prompt with no action taken; blue team2's cycle log is **0 bytes** — it produced literally nothing. Both were killed when the window closed at 06:01. Harness synthesized both REPORT.md files ("opencode did not write REPORT.md"). Red's own numbers are healthy (38 ok / 0 failed actions), so this run is a blue-side/engine failure dressed as a red success.

## Findings
- [engine] A run whose verdict is NO INTERACTION exits rc=0 and the dashboard records `succeeded`; the failed thing is only visible inside evidence. (run.log L417 vs `evidence/run-4d86028c-run6/test.json` `verdict.status`)
- [engine] Both blue teams shared one endpoint/model; the harness itself predicted the outcome at launch — "TEZ_CYCLE_TIMEOUT=1500s over 8 min gives each ~4 min" (run.log L285) — yet still started one 8-min cycle per team and cut both at the window. team2's cycle only started at T+5 (serialised behind team1) and left a 0-byte `blue-team2/cycles/last-timeout.partial.log`.
- [engine] `--skip-deploy` re-scrim ran on a range whose pre-T0 verify had `pins_registered FAIL` (9 pins missing) and `RESULT: FAIL` (run.log L23-37); the authoritative post-staging verify passed the same path silently — nothing in this run shows the pin gap being re-checked before T0.
- [tlaloc] Confidence gating fired 7× in 8 min: every `low_confidence` event is `question="pressure_count"`, `top_prob 0.559 < theta 0.6`, falling back to `expected/default` (`evidence/red/events.jsonl`, 10:53:02–11:00:41 UTC). One per cycle — a systematic prompt/calibration issue, not a one-off.
- [tlaloc] 0 restore-reactions is structural here: with blue never restoring, the gate (≥3) can only be met via the "≥15 min after prior kill" branch, and the scored window was 8 min. (`INTERACTION.md §Red`; threshold semantics in docs/rehearsal-gates.md)
- [tlaloc] tlaloc's journal is only 38 lines and ends with a paramiko teardown traceback (`AttributeError: 'NoneType' object has no attribute 'time'` in `paramiko/file.py __del__`) at 11:01:35 (`evidence/red/tlaloc-journal.log` L29-36). Cosmetic at exit, but it is the only stderr in the run.
- [harness] INTERACTION.md says "79 red events" while the captured aggregate `evidence/red/events.jsonl` holds 113 JSON lines (61 action, 25 decision, 8 c2_probe, 8 decision_result, 7 low_confidence) — the header count doesn't match the evidence it cites.
- [harness] Minute snapshots skip T+005: files are `events-T+000…004,006,007.jsonl` (`evidence/red/`), so any event between the 05:57 and 05:58 pulls exists only in the aggregate; monitoring cadence dropped a tick.
- [harness] INTERACTION reports "cycles rc=0: **0** of **0** logged" while also counting 2 window cuts — denominator zero makes the "of N" field meaningless (INTERACTION.md §Blue).
- [tlaloc] Red's own report claims 10 impacts / 7 takedowns with 27 artifacts and 8 live C2 callbacks on 8 boxes (`evidence/red/report.md` §Pressure) while blue recorded 0 restores — consistent with red acting into an unrepaired estate, and with the restore table (40 entries, `evidence/red/restore-table.json`) never being exercised.
- [dashboard] Batch row says state `succeeded`, and the run's own verdict is NO INTERACTION — the two surfaces disagree by design; worth surfacing verdict.status in the run list. (`analysis/batches/A3.json` vs test.json)

## Loose ends
- `pins_registered FAIL` at pre-T0 verify: did the post-staging verify clear it, or is the missing-pin set the reason blue's monitor showed services "up" that were never pinned? Not resolvable from this run dir.
- run.log L140 vs L227: seed manifest "8 boxes" then "1 box" after the director restart — possibly a per-team or incremental report rather than a regression; cannot tell from this run alone.
- Why team2's cycle never wrote a byte (agent spawn failure vs. LLM lock starvation) — the partial log cannot distinguish them; needs the harness-side cycle runner log, which is not in this evidence tree.

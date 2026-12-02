# run-b484bcfd — scrim-one-light / deploy (succeeded, rc=0, 2026-11-17 23:22)

**One line:** The immediate retry after run-c12ac6f0's template-destroying reclaim deployed cleanly (91 min, templates rebuilt from scratch), then a later manual scrim on the same range returned NO INTERACTION while its own artifacts disagree about whether red ever ran.

## Facts
- engine ref `prep-snapshot` @ `cceeb9ba5e4f`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 2 teams (152,153); mgmt 10.0.0.254; params `teams=2, scoring_vmid=3300`.
- DB: created 23:22:54, started 23:22:56, ended 00:54:00 → **5463 s**; `rc=0`, `stage='phase 8/8 seed'`.
- Phase starts: p1 23:23:31, p2 23:23:33, p3 23:38:52, p4 23:39:46, p5 23:57:59, p6 23:58:00, p7 23:58:10, p8 00:52:45.
- Exit path (`run.log:3290`): `[dashboard] succeeded rc=0`; log tail is `scrim-one-light is live`, `START HELD`, admin/scoring/team credentials printed to stdout.
- Rebuild after the previous reclaim: estate `templates.engine_template_vmid=3440` created 23:37:38, goldens 3450/3451/3452 at 23:53:14 (`comp/estate-state.json` resources).
- Scrim on this range, set `run-8ea0ed6a` (kind=scrim, `created_by.script=run-agent-scrim.py`, worktree `.../runs/run-7b0a0ed4/engine`, rev `cceeb9b`), created 01:00:18, phases `verify 01:00:19`, `blues 01:04:56` — **no `event` phase, `t0=null`, `phase=blues`**.
- Scrim verify (interim, `verify.log` rc=0): team1 2/5 services UP (`db01-sql`, `web01-http`, `win02-ftp` DOWN), team2 4/5 (`win02-ftp` DOWN); pins/misconfig/isolation all PASS.
- Verdict `NO INTERACTION`: gates 4+/5-/na2 — red takedowns 4 (>=6 FAIL), restore_reactions 0 (>=3 FAIL), tactics 6 PASS, windows_footholds 2 PASS, blue cycles 0 logged (FAIL), restorations 0 (FAIL), notebook 0 (FAIL), timeouts 0.
- `test.json` agents: `{"red": {"present": false}, "blue": {"present": false}}`; `REPORT.md` §Red: "No red agent took part in this run." Yet `INTERACTION.md` was "Generated 2026-11-18 01:22 from 48 red events" with 4 takedowns / 38 ok, 2 failed actions.
- Scrim teardown 01:22:59 by `destroy-competition.py`: estate `[destroyed 10]`, red01 3460 destroyed, but `resources` still lists engine_template 3440 + goldens 3450-3452.

## What happened
This deploy started 4.5 minutes after the reclaim of run-c12ac6f0 finished, so it had to rebuild the engine template and all three goldens (23:37 and 23:53) before the box phases — the visible cost of the failed attempt's full-destroy reclaim. It still finished in 91 min, printed `START HELD`, and stored a correct estate (14 resources incl. 6 team boxes and 3 bridges). Two hours later a manual scrim (`run-8ea0ed6a`, `keep_range: true`, `duration_min: 10`) verified the live range, passed verify, entered `blues`, and then stopped recording phases at 01:04:56 — there is no red phase, no event/T0, no capture. Nevertheless at 01:22 the artifact generator emitted a full 11-row gate table from 48 red events: 4 takedowns, 2 Windows footholds, 6 tactics. Red demonstrably acted in the range while the same set's `test.json` and `REPORT.md` say red was absent, and blue logged zero cycles, so the verdict is NO INTERACTION. The teardown then destroyed 10 resources but left the four template/golden entries in the estate's resource list.

## Findings
- [harness] Same evidence set contradicts itself: `test.json` `agents.red.present=false` and `REPORT.md` "No red agent took part" vs `INTERACTION.md` "48 red events", 4 takedowns, 2 Windows footholds (`test.json` §agents; `REPORT.md` §Red; `INTERACTION.md` §Red). The presence flags are read before staging and never reconciled with the red event stream — the dashboard would show "no agents" for a run with real red activity.
- [harness] A scrim that stops after `blues` (no `event`, no `t0`, no `capture`) still gets a scored verdict 18 min later, with blue's three gates marked FAIL. `run.json` phases end at `blues`; `INTERACTION.md` says "blue never engaged" — an aborted run is being reported as a blue failure.
- [harness] No `scoreboard-state.jsonl` was captured because the capture phase never ran; `INTERACTION.md` therefore labels this a legacy run ("run predates scoreboard-state.jsonl") and infers restorations from re-kills — misleading, the feature exists and the phase list proves it didn't run.
- [engine] A successful deploy leaves 3 of 5 scored checks DOWN on team1 six minutes later (`verify.log` §2: `db01-sql`, `web01-http`, `win02-ftp`), with all 5 pins registered — deploy success does not mean the scored services are up.
- [engine] Normal scrim teardown destroys 10 but leaves engine_template 3440 and goldens 3450-3452 listed as live resources in `comp/estate-state.json`, so the estate and its `teardown.done` disagree about whether the range is gone; a later reclaim (`run-64e33d5e`) has to carry them as another run's.
- [comp:scrim-one-light] The Compfile's own vmid reservation comment (engine 3300, tpl 3440, goldens 3450-3459, red01 3460) is duplicated verbatim in `snap-trial-c2`'s Compfile — two competitions claim one vmid block (`comp/Compfile` head, `runs/run-83cdabc5/comp/Compfile`).

## Loose ends
- Why the scrim's phase journal stops at `blues` while red events continue is not recorded (no harness log after 01:04:56); could be a killed harness process, and `test.json` has no `interrupted` flag to say so.
- Whether 3440/3450-3452 were actually still destroying on the hypervisor when this run ended is unproven from the state alone.

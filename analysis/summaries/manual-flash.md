# manual-flash — scrim-one-light / manual `run-agent-scrim.py` (no DB row, no dashboard state/rc; 2026-11-23, 15:15 → 22:04 local)

**One line:** Not a queue run at all — a hand-driven evening of 2-team 30-min scrims of scrim-one-light launched from `start.sh` inside a leftover engine worktree: 4 failed attempts logged, then one full event that finished with **blue 4 cycles rc=0 / 2 timeouts and no red report at all**.

## Facts
- What it is: a dir in `runs/` with **no DB row** (`runs` table: no match for `manual-flash`) whose `engine/.git` is a gitdir pointer into the dashboard's engine mirror (`/home/hna/tez-dashboard-data/engine/.git/worktrees/engine1`), checked out at **78512ca24dd2 = `fix/scrim-core-2h`** (the same commit `run-04efb6db` ran). `start.sh` (mtime 21:23:38, the minute `run.log` starts) sources `…/tezcatlipoca-dashboard/.env`, cds into `manual-flash/engine` and execs `run-agent-scrim.py --competition scrim-one-light --comp-dir …/run-84f36292/comp --teams 2 --duration-min 30 --blue-model qwen3.8-flash-next --red-model k2 --llm-base-url https://litellm.dawgsec.com/v1 --blue-concurrency 2 --cycle-timeout 600 --skip-deploy --keep-range`.
- Five logs = five launches: `run-attempt1.log` 15:15:23 (key `run-4e8b3eca/…/run-c5625d98-run8`), `run-attempt2.log` 15:25:39 (run9), `run-attempt3.log` 15:26:54 (run10), `run-destroyed.log` 15:38:59 (run11), `run.log` 21:23:38 → 22:04:16 (`run-84f36292/…/run-166a1729`, 40 min 38 s wall).
- `run.log`: engine 10.0.0.254, teams 152/153, red01 10.0.0.245; fire test `down_detected=True restored=True healed=True` (`run.log:45-49`); `scoring loop was PAUSED (left by the previous teardown) — unpaused (HTTP 200)` (`run.log:37`); tlaloc seeded 6/6 boxes before T0 (`run.log:163`); T0 21:32:50 after 7 min red setup; 4 injects; blue cycles T+5/T+10/T+13/T+20 `rc=0`, T+0 and T+22 `TIMED OUT`; artifacts `absent=16, ok=37, files=53`; `--keep-range` left the range up (`run.log:721-722`).
- Exit path of `run.log` (`:722-726`):
  ```
  WARNING: RED-TEAM.md is ABSENT although this run had a red agent — that side's narrative is not in this folder
  DONE — reports + evidence in …/run-84f36292/comp/.automated-tests/run-166a1729; …
  ```

## What happened
Attempts 1-3 died before T0: the fire test refused a pre-existing nginx outage on team1 web01 (`run-attempt1.log:107`), attempt 2 was cut off mid-restore, attempt 3 crashed on `FileNotFoundError: … 'vendor/nakon'` (`run-attempt3.log`, `guests/converge_ops.py:38` → `nakonops/nakon_bundle_ops.py:19`) because the hand-made worktree had no submodule. Attempt 4 ran the whole 30 min but **all 6 blue cycles timed out** (`run-destroyed.log:424,491,547,620,675-676`) and then died in final evidence capture with `ValueError: /api/teams is not JSON: ''` (`:726`, `scrim/quotient_api.py:90`). The evening's last launch (21:23) worked: fire test clean, red seeded 6/6, blue 4 good cycles, then red's report never appeared — nothing staged under `/tmp/ba`, "check NOPASSWD on red01 for cp/chmod" (`run.log:705,710`).

## Findings
- [tlaloc] Red's report staging failed on a **successful** event: `nothing staged under /tmp/ba — the sudo -n cp staging chain produced no report-*.md` (`run.log:710`) → `RED-TEAM.md is ABSENT` (`run.log:724`), while red's own state (`world.json`, `events.jsonl`) pulled fine (`run.log:719`). Red ran; it just never filed its narrative.
- [engine] `evidence.stage_capture` → `quotient_api._team_tid` crashes the whole teardown path on an empty `/api/teams` body (`run-destroyed.log:726`); the same empty-services body is only a warning in teardown (`run-00ce4c7d:25-26`, `run-017cac40:25-26`, `run-1a114c1b:26-29`). Here it is fatal — one signature, two severities.
- [engine] Blue cycle timeouts dominated both events: 6/6 in `run-destroyed.log`, 2/6 in `run.log`, always the first cycle (`T+0`) and the last (`T+21/22` at the event window) — with `--cycle-timeout 600` and `--blue-concurrency 2`.
- [dashboard] This run bypassed the queue: 6.8 MB and a whole evening of range activity with **no `runs` row**, no stage events, no `comp/` copy, and the operator's `--skip-deploy --keep-range` state invisible to the dashboard. AGENTS §"Range runs go through the dashboard" is violated in practice, and an orphan worktree of the dashboard's engine mirror is left behind inside `runs/`.
- [engine] Attempt-1's refusal message tells the operator to fix nginx **by hand** (`./mybox web01 '… systemctl unmask nginx && … start nginx'`) (`run-attempt1.log:107`) — a documented workaround path in the failure text, against AGENTS §"no workarounds during a run"; the clean alternative (`redeploy-competition.py --boxes web01 --mode rollback-ready`) is offered in the same line.
- [comp:scrim-one-light] `run-166a1729` is the estate whose boxes (vmid 1721/1722) show up as "ANOTHER run" tag collisions in `run-017cac40:37` and `run-0f3d3223:47-48` — this manual range was still holding those vmids 11 days later.

## Loose ends
Is a `run-166a1729` verdict/seal ever recorded? `run.log:726` asks for `test-artifacts.py verify scrim-one-light run-166a1729 --seal`; the tree lives in `run-84f36292/comp/.automated-tests/`, outside this batch. Both events used the same endpoint (`run-destroyed.log:49` = `run.log:50`, litellm public), so the 6/6 → 4/6 cycle-timeout difference is not explained by config in these logs.

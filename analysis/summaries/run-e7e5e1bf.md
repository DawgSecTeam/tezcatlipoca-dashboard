# run-e7e5e1bf — snap-trial / deploy (succeeded, rc=0, 2026-11-13 13:14)

**One line:** A clean one-box deploy for the snapshot-reset trial: 26 min, nearly 15 of them building the engine template, then the range was started, redeployed twice and destroyed 13 min later — this run's dir holds no evidence of the trial's three rounds.

## Facts
- engine `prep-snapshot` @ `c225f0c82897`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (151); `scoring_vmid=3300`; mgmt 10.0.0.254; `--hold-start`; `red.c2 off`, `assume_breach_depth 1`.
- DB: created 13:14:45 → ended 13:40:28 = **1542 s**; stage `phase 8/8 seed`; rc=0.
- Phases (`run.log:2659-2670`): engine_template_build **890.9 s**, red_prepare 268.3 s, golden_build 101.8 s, wait_cloud_init 68.3 s, create_engine 40.6 s, engine_from_template 34.9 s, wait_boxes_ssh 25.7 s, wait_engine_ssh 21.3 s, apply_team_boxes 14.0 s, push_event_conf 13.3 s, snapshot 12.3 s, prep_apt 6.0 s.
- Exit path (`run.log:2673,2679,2693`): `snap-trial is live` / `START HELD: the competition is NOT started` / `[dashboard] succeeded rc=0`.
- Estate: 0 resources at capture; log shows one Debian web01 (`192.168.151.240`) plus engine, red01 (vmid 3460, 10.0.0.249) and one golden.
- The only evidence set in the dir is `run-de35eb33`, created **13:53:51** by `destroy-competition.py` (worktree `.../run-da4006ea/engine`, rev 850ae5b), kind `deploy`, `phases: []`, `agents {red:false, blue:false}`, no verdict — a teardown artifact, not a scrim.
- Post-deploy lifecycle in the DB (other run ids): start run-982cbf1a 13:41 ok (6 s) → redeploy run-33d0ae39 13:42 failed (1 s) → redeploy run-f3e3d0d6 13:45 ok (122 s) → start run-a3fd8cc8 13:49 failed (15 s) → destroy run-da4006ea 13:53 ok (68 s, `teams-only`).
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-13/run-e7e5e1bf/`; paths below are run-relative.

## What happened
The deploy built a fresh engine template (14.8 min), planted the single Debian box, snapshotted it as the prepared restore point and stopped held, with red disabled (`red.c2 off`) as the trial design intends. Fourteen minutes later the range was started, then a redeploy failed in one second and a second redeploy succeeded; a second start failed after 15 s, and a `teams-only` destroy removed the range at 13:53. That destroy is what wrote the evidence set in this dir — the prepare→arm→reset rounds the trial exists to prove are not recorded here.

## Findings
- [engine] A one-box trial spends 890.9 s (58% of the run) building the engine template; the template build dominates any small range and is the cost to amortise before more one-box trials (`run.log:2659`).
- [engine] `red_prepare` still costs 268.3 s with `red.c2 off` and depth 1 (`Compfile` + `run.log:2660`) — the phase's fixed overhead is not gated on whether a C2/implant matrix is needed.
- [harness] The run's evidence set is written by the *later destroy*, not by the run: `run-de35eb33/test.json` has `phases: []`, both agents absent, `duration_sec: null`, yet the dir is listed as "scrim evidence in this run" (`test.json.created_by.script = destroy-competition.py`, created 13:53:51).
- [dashboard] The trial's actual rounds are five separate dashboard rows over 12 min (start/redeploy/redeploy/start/destroy), so no single run record shows the prepare→arm→reset sequence the snapshot feature is validated by; two of the five failed (run-33d0ae39 1 s, run-a3fd8cc8 15 s).
- [comp:snap-trial] The competition ships a `red.c2 off` profile and a one-box, one-team shape, so `windows_footholds`/`injects` are permanently n/a for it; any interaction gates on this comp can never score (`Compfile`).
- [dashboard] The deploy banner again prints every login (admin/scoring/team/medic/box credlist) into `run.log:2681-2690`; no redaction on the dashboard side.

## Loose ends
- Why run-33d0ae39 failed in 1 s and run-a3fd8cc8 in 15 s; their dirs are separate and were not part of this batch, so the cause is unproven here.
- Whether the trial's three rounds were ever recorded elsewhere; nothing in this workspace's `.automated-tests` contains a scrim or phase log.

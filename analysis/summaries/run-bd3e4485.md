# run-bd3e4485 — sliver-practice-4box / scrim (cancelled, rc=-15, 2026-11-12 00:22)

**One line:** The scrim was cancelled after 41 silent minutes in `deploy`; the workspace shows a deploy that never logged or registered anything, and an empty "deploy" evidence set created after the cancel.

## Facts
- engine ref `main` @ `242bb9b3dd90`; comp `sliver-practice-4box`; 1 team (165); mgmt 10.0.0.253; scoring vmid 2700; `--keep-templates`; `duration_min 45`, `cycle_timeout 1500`.
- DB: created 00:22:15, started 00:22:16, `cancelling` 01:03:07, `cancelled` 01:03:08 → **2451 s**; `rc=-15`, `stage='deploy'`, `error=null`.
- `run.log` is **7 lines / 1.5 KB** and contains no progress at all:
  ```
  1: $ engine origin/main @ 242bb9b3dd90
  3: [00:22:17] run dir: .../comp/.automated-tests/untagged-20261112-052215
  5: [00:22:17] $ ...python -u create-competition.py --competition sliver-practice-4box --comp-dir ...
  7: [dashboard] cancelled rc=-15
  ```
- Nothing between 00:22:17 and the cancel: no phase line, no preflight line, no error.
- `.deploy_state.json` written at 01:02 (contains the generated box/admin passwords — see Loose ends); `.deploy.lock` 0 bytes at 00:22.
- Estate: `last_phase=6`, `mgmt_ip` not set, **`resources=[]`**, no teardown. Nothing the deploy may have created was registered.
- Evidence sets: `untagged-20261112-052215` (scrim, `phase=deploy`, no verdict, `run.json`+`test.json` only, `evidence/` empty) and `run-654f32de` (kind `deploy`, **created 01:03:46 — 38 s after the cancel**, `phase=None`, no verdict, no test.json).

## What happened
The dashboard launched the scrim, `run-agent-scrim.py` created its untagged test folder and invoked `create-competition.py -u` for the staging deploy. That child then produced no output for 41 minutes. The operator cancelled at 01:03; the driver was killed with SIGTERM (rc=-15) and the dashboard recorded `cancelled`. No phase had ever been reported, so the workspace stayed empty: no engine template, no bridges, no team boxes — either the deploy never reached phase 1, or it created nothing yet and the cancel left it there. Afterwards the harness still wrote out a `deploy` evidence set (index `run-654f32de`) at 01:03:46 with no verification, no test.json and an empty evidence tree, so the workspace now claims a deploy happened where the dashboard has no record of one.

## Findings
- [engine] A staging deploy emitted **zero output for 41 minutes** and registered zero resources (`run.log:1-7`; `comp/estate-state.json resources=[]`). There is no heartbeat, phase banner or preflight line to tell an operator whether it is working or wedged — the `[dashboard] cancelled` line is the only thing in the log after start.
- [engine] The deploy lock and secrets file were written (`.deploy.lock` 00:22, `.deploy_state.json` 01:02 — passwords generated at 01:02, i.e. 40 min in) while no resource was ever registered: whatever the deploy was doing, it was still before phase 2 after 40 minutes.
- [harness] After a SIGTERM the scrim wrote a `deploy` evidence set (`run-654f32de`, created 01:03:46) with no `test.json` and an empty `evidence/`, so the run dir presents an unverified "deploy" artifact for a deploy that was killed. `comp/.automated-tests/index.json`.
- [dashboard] `error=null`; the only signal of a 41-minute hang is `rc=-15` and the duration. The dashboard has no "no progress" or "stalled" detector even though its own stage events stopped at seq 3.
- [dashboard] `state=cancelled` with `stage=deploy` and `last_phase=6` in the estate (`comp/estate-state.json run.last_phase=6`) disagree: the dashboard says the run never left the deploy stage, the estate claims phase 6. No `last_phase` value should exist for a deploy that never reported a phase.
- [engine] `--keep-templates` is passed on a range that has no templates yet in this workspace, and the cancelled run leaves the flag's effect invisible — no template is recorded either way.

## Loose ends
- `comp/.deploy_state.json` holds `box_password`, `box_creds` and `admin_password` in plaintext (mode 0600) outside `estate-state.json`. It is not in `dashboard/workspaces.py:_STATE_NAMES`, so a fresh seed would copy it if it ever appeared in the definitions repo, and the reclaim/evidence collectors do not obviously exclude it. Not copied here.
- What the child hung on (PVE lock? `rm -rf /opt/nakon/*`? the `--red-tunnel off` path?) is not recoverable: there is no deploy.log for `untagged-20261112-052215` and the cancelled process left no stderr.
- Same range was re-attempted later as **run-7f9b1c50**, which failed in phase 7 (Sliver target).

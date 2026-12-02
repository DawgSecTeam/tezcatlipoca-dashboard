# run-a1cab02d — vyos-smoke / deploy (succeeded, rc=0, 2026-11-24 08:05)

**One line:** The VyOS in-path firewall deploy succeeded in 18 min, then a 8-minute scrim on it ran with **no red agent at all** and still produced a seven-gate NO INTERACTION verdict.

## Facts
- engine ref `prep-snapshot` @ `a89c0faf6d6b`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (159); scoring vmid 3340; mgmt 10.0.0.253; comp `vyos-smoke-2026-10-08`, `firewall_dnat 22->192.168.{tid}.2`, `red01_ip 10.0.0.246`, `red01_vmid 3530`.
- DB: created 08:05:43, started 08:05:44, ended 08:23:45 → **1081 s**; `rc=0`, `stage='phase 8/8 seed'`.
- Phases: p1 08:05:54, p2 08:05:57, p3 08:06:59, p4 08:07:31, p5 08:08:30, p6 08:09:00, p7 08:09:07, p8 08:22:27.
- Exit path (`run.log:206`): `[dashboard] succeeded rc=0`; tail `vyos-smoke-2026-10-08 is live`, `START HELD`, `Box login: medic / …` (not copied).
- Firewall path proved in-log: `fw01 clones the vyos-provision template ... generated set-command passes ... firewall_dnat` (`run.log:21-25`), `[5] firewall_bootstrap 16.4s`, `[5] verify_in_path 6.0s`.
- Red at deploy time: `red01: cloning vmid 3530` (`run.log:143`), `tlaloc: staged on red01 (10.0.0.246) — no implant deployed` (`:149`), `range PREPARED, not armed (--hold-start)` (`:169`); red01 later destroyed by teardown (`estate teardown.red01 "destroyed red01 vmid 3530"`).
- Scrim on this range, set `run-ae9e50c8` (kind=scrim, worktree `.../runs/run-c1d100d5/engine`, rev `a89c0fa`), created 08:55:03, `duration_min 5`, `keep_range: true`; phases verify 08:55:04 → blues 08:57:09 → red 08:57:10 → (no `event`, `t0=null`) → teardown 09:03:24.
- Verify (interim, **rc=1**): `[2/5] SERVICES team1: 0/0 services UP`; `FAIL pin(s) never registered on the scoreboard: web01-dns, web01-http`; isolation/firewall/plant_coverage PASS.
- `test.json`: `agents {"red": {"present": false}, "blue": {"present": true, "teams": 1}}`; `REPORT.md`: "No red agent took part in this run." Red evidence dir is **empty** (`evidence/red/` 0 files); 0 red events.
- Verdict **NO INTERACTION** 2+/7-/na3: takedowns 0/6, min_team 0/1, restore_reactions 0/3, tactics 0/4, cycles 0/2, restorations 0/2, notebook 0/10 all FAIL; stalls 0 PASS, timeouts 0 PASS, max_simultaneous_down n/a; `verify.exit_code=1, interim=true`.
- Timing sidecar: `7 / red_prepare 798s` (13 min) is the deploy's phase-7 cost; teardown at 09:03:24 by `destroy-competition.py`, estate `[estate] destroyed 8`.

## What happened
The VyOS deploy is a clean success: template, engine, box, in-path firewall bootstrap with a live set-command apply, DNAT path verification, then phase 8 seed and hold. It also staged tlaloc on red01 (vmid 3530, 10.0.0.246) and explicitly left it unarmed. The deploy's phase 7 (`red_prepare`) took 798 s. Thirty minutes later a short manual scrim attached to the range: the interim verify failed on the scoreboard pins (`web01-dns`, `web01-http` never registered), the harness recorded **red absent** and started blues anyway, then a red phase that lasted barely a minute and produced zero events. With no T0 and no event phase, the artifacts generator still emitted an 11-row gate table and a NO INTERACTION verdict that reads as a blue failure ("blue never engaged") — when in fact the range had no red agent to engage with. Teardown destroyed 8 resources and red01.

## Findings
- [harness] A scrim with `agents.red.present=false` (and an empty `evidence/red/`) still runs to completion and emits a gate table + NO INTERACTION verdict (`test.json` §agents, `REPORT.md` §Red, `INTERACTION.md`). Seven gate failures are attributed to red/blue quality when red never existed; the harness needs a REFUSED/NO AGENT verdict.
- [harness] The only verify is the **interim pre-staging** one (`run.json` phases start with `verify`, `test.json verify.interim=true`), and it failed rc=1 (`pins_registered: web01-dns, web01-http`); the authoritative post-staging verify the log itself promises ("The pre-T0 verify after staging is the authoritative one") never ran, so a real scoreboard-registration failure went unadjudicated.
- [engine] `red_prepare` consumed 798 s of the deploy (the largest phase) and left red01 staged-but-absent from the scrim's view — the deploy believes red is prepared, the harness believes red is missing, and nothing reconciles the two (`run.log:169` vs `test.json agents.red`).
- [comp:vyos-smoke] Two pinned checks (`web01-dns`, `web01-http`) never register on the scoreboard while "EXPECTED-PINS" is not checked here; the verify calls it "the regression-4x1 same-TYPE collapse shape" (`verify.log` §2) — a scored-service gap that survives a successful deploy.
- [engine] The 0/0 services reading ("no services reported yet — engine may not have scored a round") plus "engine intentionally paused" means the scrim started while the engine had not scored; that is a range-readiness condition, not a blue weakness.
- [dashboard] `deploy succeeded` is the only row; the failed verify + NO INTERACTION scrim are visible only as an evidence set inside the run dir, and that set's `index.json` says `"comp": "comp"`.
- [engine] Compfile says `red01_ip 10.0.0.246` and preflight accepted it as UNVERIFIED against 3 agentless guests (`run.log:20`); the same code path would accept an IP already taken by an agentless VM.

## Loose ends
- Why red01 (vmid 3530, present in the estate and destroyed later) was invisible to the scrim cannot be proven from this run: there is no red-side log, only the harness's "absent" flag.
- `[5/8]` firewall bootstrap timing (16.4 s) looks too fast for a live VyOS cutover; the log says it was verified, so I did not treat it as a defect — but it is worth one manual check on a future VyOS run.

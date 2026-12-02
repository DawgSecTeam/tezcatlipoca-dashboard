# run-2cd2e47c — cde-2026 / scrim (failed, rc=1, 2026-11-17 16:44)

**One line:** A 90-minute scrim that deploys its own range got all the way through AD
promotion in phase 7 and then died on red01: the disk-grow step dialed SSH into a freshly
cloned red01 that was not listening yet, so the whole scrim aborted after 1h31m with the
estate left standing.

## Facts
- DB row: queued 16:44:59, started 16:45:01 @ `bf89681c7943` (ref `main`), ended 18:16:04
  state=`failed` rc=1, error field empty. 1h31m wall clock, ~95% of it inside the deploy.
- Command (`run.log:2`): `run-agent-scrim.py --competition cde-2026 --comp-dir …/run-2cd2e47c/comp
  --teams 2 --duration-min 90 --red-model k2 --blue-model qwen3.8-flash-next --blue-watchdog
  --cycle-timeout 1200 --scoring-vmid 1278 --team-identifiers 127,128 --engine-mgmt-ip
  10.0.0.251 --keep-templates --blue2-base-url https://litellm.dawgsec.com/v1 --blue2-model
  qwen3.8-27b` — no `--skip-deploy`, so the scrim built its own range (T0 never happened).
- Engine ownership run id minted by this deploy: **run-808cfc2c**
  (`comp/.automated-tests/untagged-20261117-214500/deploy.log:31`; `comp/estate-state.json §identity`).
- Phases: 1–6 clean, `[7/8]` reached (deploy.log:947); engine template 1418 + goldens
  1428–1431 reused "kept for reuse (rebuilt only on hash drift)" (deploy.log:12–17); 8 team
  boxes + both AD forests done (ftp01 joins at deploy.log:940, `/opt/nakon/…/20261117-230643` UTC).
- No verdict, no gates: nothing ran past staging. Exit path (`run.log:57–66`):
      `File "…/engine/deploy_lib/phases/final.py", line 97, in phase7_domains_and_final`
      `    red_summary = tlaloc_ops.plant_assume_breach(ctx, start_loop=False)`
      `File "…/engine/red/tlaloc_ops.py", line 607, in plant_assume_breach` →
      `RuntimeError: red01's disk could not grow to 60G — the C2 needs it (ssh: connect to host 10.0.0.247 port 22: Connection refused)`
      plus the deploy's own hint: `[!] Deploy failed during phase 7 … Resume with: … --from-phase 7 --yes`.

## What happened
The scrim's embedded deploy reused the cde-2026 templates that run-425e6b8d's crashed deploy
had left behind (`--scoring-vmid 1278 --team-identifiers 127,128 --engine-mgmt-ip 10.0.0.251`
are that range's slots, freed by run-fa766346's teardown at 01:36 the same morning). Phase 7
cloned red01 (vmid 1661 from base-ubuntu24.04/955), resized its disk through the Proxmox API,
then immediately dialed `ssh 10.0.0.247` to run growpart/LVM inside the guest — the guest had
no listening sshd yet, so one 10-second-timeout probe decided the outcome. rc=1, no retry, and
the whole 1h31m of build stayed live and unreclaimed. Two hours later `resume_deploy`
run-c62529ee (20:06→20:12, rc=1) and run-4f84acff (20:12→22:06, rc=0) finished this same
workspace, and scrims run-46f88c2d (22:17) and run-be6e9f6f (23:09) ran the range to a verdict.

## Findings
- [engine] Root cause of the failed build phase: the Proxmox branch of
  `resize_red_disk` performs the API resize and then fires exactly one `ssh … -o
  ConnectTimeout=10` at the fresh red01 (`red/tlaloc_ops.py` at bf89681, lines 932–1000 —
  compare the gcp branch at `:1152–1158`, which polls up to 300 s on the same channel).
  A just-cloned red01 has no boot wait on the proxmox path, so this is a race, not an
  infra fault. run-425e6b8d passed the same line 16 h earlier ("red01 disk 15G -> 58G",
  `run.log:991`) — timing-dependent by construction.
- [engine] The message blames the disk, not the boot: "red01's disk could not grow to 60G —
  the C2 needs it (ssh: connect to host … Connection refused)" (`red/tlaloc_ops.py:660–664`
  at current main, `:607` at the run's rev). Nothing in the log says whether the resize API
  call itself succeeded.
- [engine] `red01 : cloning vmid 1661 from template base-ubuntu24.04 (vmid 955)` is the last
  red-line printed (`deploy.log:949`) — no `Waiting for 10.0.0.247 to accept SSH` line exists,
  unlike the engine's own boot wait (`run.log` of run-425e6b8d:34). So no readiness gate at all.
- [dashboard] Auto-reclaim is wired only for `action == "deploy"`
  (`dashboard/runner.py:942–943`); a **scrim whose embedded deploy fails reclaims nothing** —
  so the 8 team boxes + engine + red01 that this run built stayed live with a failed row and no
  `teardown` record, which is the same poisoned-retry trap the 2026-11-08 directive exists to
  kill (see `known-issues: A failed deploy's reclaim throws away the templates it built` —
  the teams-only reclaim at `runner.py:973–976` now keeps templates, so that part is fixed).
- [dashboard] Evidence in this dir is mostly other runs': `untagged-20261117-214500` is this
  run (deploy staging, `deploy.log` 79 KB, no verdict); the sets `run-808cfc2c` (verify phase
  only, no verdict) and `run-808cfc2c-run2` (**NOT READY, 11 pass / 1 fail**, generated
  2026-11-18 00:44) belong to scrims `run-46f88c2d` and `run-be6e9f6f`
  (`dashboard.log:599,605`). Cross-reference those ids; nothing here attributes the verdict.
- [dashboard] DB `error` field is empty for a run that failed 1h31m in; the reason survives
  only in the traceback tail (`run.log:63`).
- [comp:cde-2026] `comp/Compfile:14–18` pins `red01_vmid 1661` / `red01_ip 10.0.0.247`, and
  preflight could not verify either IP ("UNVERIFIED (5 running guest(s) have no agent: 137,
  148, 165, 223, 262)", `deploy.log:19–22`) — the same blind spot as run-425e6b8d, now with a
  fifth agentless VM on the node.
- [harness] The scrim harness's own verdict for a deploy-phase failure is just
  `stage_deploy` re-raising the deploy's stderr tail (`scrim/staging.py:167` in `run.log:39–45`);
  the harness records no gate table for it, so `test.json` of the untagged set is a stub.

## Loose ends
- Whether red01 (10.0.0.247) was genuinely still booting or an unreclaimed red01 from
  run-425e6b8d's lineage still answered on that IP — the port was *refused*, not timed out,
  which argues "nothing listening", i.e. boot race. Cannot prove from this run dir alone.
- What made run-c62529ee's resume fail at 20:12 while run-4f84acff's identical resume succeeded.

# run-0439dab9 — scrim-one-light / deploy (failed, rc=1, 2026-11-17 17:52)

**One line:** 41-minute deploy that reached phase 4/8, planted the two Linux goldens fine, lost the Windows golden (win02) to SSH-unreachable, and whose automatic reclaim then destroyed the golden/engine templates in FULL mode — plus a probable orphan golden left on the node.

## Facts
- engine ref `prep-snapshot` @ `d9945113` ; endpoint https://10.0.0.150:8006 node proxmox datastore hdd tpl 955, engine-mgmt **10.0.0.254** (explicit, DB params `scoring_vmid=3300`, `team_identifiers=152,153`).
- Derived band: engine 3300 / engine template 3440 / goldens 3450+ (`run.log:16`) — `ENGINE_TEMPLATE_VMID_OFFSET=140`, `GOLDEN_VMID_OFFSET=150` (`tezcatlipoca-engine/common/constants.py:120,124`).
- Timings (`comp/.deploy-timings.jsonl`): ph2 engine_template_build **1882.7 s**, create_engine 56.1, wait_engine_ssh 35.9; ph3 engine_from_template 52.6; ph4 golden_build **428.3 s → raised**. Total 17:52:04→18:33:27 (41 min).
- Phase events 1-4 recorded; `stage="phase 4/8 golden_set"`, `error=None`, rc=1.
- Estate doc at death: `run.last_phase=3`, `resources=[]`, `templates.engine_template_vmid=3440` hash `0d7b3887…`, roster planned team vmids 1720-1722 / 1730+ (never created), `teardown` block written later by the reclaim.
- Exit path (`run.log:10479-10533`):
  > Nakon plant FAILED steps: 2 — [win02-golden] FAILED: [Errno None] Unable to connect to port 22 on 192.168.152.240
  > RuntimeError: nakon deploy failed rc=1 (2 FAILED steps above)
  > [dashboard] failed rc=1 / [dashboard] auto-reclaim destroy submitted: run-4b92672a

## What happened
Preflight found **unconverted leftovers of this competition's own prior attempt** at vmid 3440 (engine template) and 3450 (win02 golden) and said phase 2 would reclaim them (`run.log:14-15`); the mgmt IP .254 and red01 .245 were both **UNVERIFIED** (5 agent-less guests) and accepted because set explicitly. Phase 2 rebuilt the engine template in 31 min, phases 3-4 built the estate up to the golden set. In phase 4 only **2** goldens were cloned (3451 web01, 3452 db01); golden-win02 came in by the *re-entry* path — "rolling golden-win02 back to 'tz-base' before re-planting" (`run.log:9938`). win02 answered the SSH-reachability probe (`.240 reachable`), then the nakon plant could not connect to port 22; web01/db01 planted 10 and 16 steps ok. Deploy raised at phase 4; the dashboard auto-submitted reclaim destroy run-4b92672a, which ran in **FULL** mode and destroyed engine + engine_template + 3 bridges + swept goldens 3451/3452 in 49 s (see `runs/run-4b92672a/run.log`).

## Findings
- [engine] Windows golden plant has no recovery and no retry: reachability passed, SSH connect failed ~4 min later, hard raise (`run.log:9943` vs `10266/10470`). Nothing in the failure path says whether the guest was booting, sysprepping, or missing openssh.
- [engine] The golden **re-entry** path trusts an unconverted leftover from a dead run: 3450 was reclaimed and rolled back to `tz-base` instead of rebuilt (`run.log:15`, `9938`) — the box whose plant then failed. Reclaim-and-reuse of an *unconverted* Windows golden is the cheapest thing to suspect here.
- [engine] known-issues: "A failed deploy's reclaim throws away the templates it built" — **confirmed**, and stronger than the doc says: the dashboard code already passes `teams_only: True` (`dashboard/runner.py:975`, commit `6013b94` "reclaim … keeps the golden templates", same day 2026-11-17), yet the submitted destroy's DB params contain only `comp_dir`/`reason` (no `teams_only`) and the destroy banner reads **`Mode : FULL (templates destroyed)`** and destroyed this band's engine_template + goldens (`runs/run-4b92672a/run.log:19,46-58`). The keep-templates fix did not reach this reclaim.
- [engine] Probable VM leak: the destroy accounted for engine 3300, engine_template 3440, bridges vmbr152/153/vmbrR0853651d and swept 3451/3452 only. **golden-win02 vmid 3450 appears in neither the destroyed list nor the "same competition, DIFFERENT run" notes** (`runs/run-4b92672a/run.log:46-65`) — an unrecorded golden (state `resources=[]`) is invisible to the recorded-tier pass and the sweep only matches its own full tag set.
- [engine] Ownership-tag guard worked as designed: pre_stop skipped vmids 1472/1473 named `team1-web01`/`team1-db01` because they carry `comp-cde-2026;run-808cfc2c` tags — cross-competition name collision refused, not destroyed (`runs/run-4b92672a/run.log:38-39`).
- [engine] `wait_for_cloud_init` prints **"cloud-init done (rc=2)"** and returns ok — rc 2 from `cloud-init status --wait` means still running (`common/ssh_ops.py:253-255`; `run.log` first-error block). A later stricter wait exists (`guests/box_settle_ops.py:108`), so the pipeline double-checks, but phase-4 auth/DNS work runs on boxes whose cloud-init was not done.
- [engine] Evidence preservation is thin on this path: failed-run logs "preserved on the engine at /opt/nakon/failed-golden-20261117-183327" but "(no per-machine log for win02-golden)" — the one machine that failed has no log (`run.log:10482-10483`).
- [dashboard] `error=None` for a failure with a clean RuntimeError + a named phase; `stage` tracking did work (reached phase 4/8).
- [tlaloc] nothing — the run never reached red staging.

## Loose ends
- Whether vmid 3450 is still on proxmox as an orphan, or was overwritten by a later run's band; needs a node query, not this run dir.
- Whether `teams_only` is dropped by `submit()` param filtering or by the pre-`6013b94` deploy time-of-run; only a fresh failed deploy can settle it.
- 1882 s engine_template_build vs 574 s on run-07e71092 (same base, 7 days later) — unexplained rebuild cost, possibly the reclaimed leftover 3440.

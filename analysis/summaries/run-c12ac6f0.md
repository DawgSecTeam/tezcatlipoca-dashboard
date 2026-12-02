# run-c12ac6f0 — scrim-one-light / deploy (failed, rc=1, 2026-11-17 21:34)

**One line:** A 2-team `scrim-one-light` deploy built the whole range (6 boxes snapshotted `tz-ready`) and then died in phase 8/8 on a pure Python unpack bug in the fingerprint recorder; the dashboard auto-reclaimed and destroyed the templates it had just built.

## Facts
- engine ref `prep-snapshot` @ `a8cf602974d6`; node `proxmox`, endpoint `https://10.0.0.150:8006`, datastore `hdd`; 2 teams (152,153), engine mgmt 10.0.0.254.
- DB: created 21:34:53, started 21:34:55, ended 23:18:28 → **6213 s**; `returncode=1`, `error=null`, `stage='phase 8/8 seed'`.
- Phases (events table): p1 21:35:19, p2 21:35:22, p3 21:57:44, p4 21:58:45, p5 22:21:48, p6 22:21:49, p7 22:22:01, p8 23:17:31, fail 23:18:29.
- Exit path (`run.log`):
  ```
  3885:[8/8] Seeding competition and creating injects...
  3923:  Snapshotting 6 box(es) as 'tz-ready' (prepared)...
  ...
  3943:ValueError: too many values to unpack (expected 4, got 5)
  3945:[dashboard] failed rc=1
  3947:[dashboard] auto-reclaim destroy submitted: run-64e33d5e
  ```
- Failing frames (`run.log:3929-3943`): `deploy_lib/phases/seed.py:66 phase8_seed` → `_snapshots.py:74 snap_prepared` → `prepared/fingerprint.py:85 record` → `:110 capture` → `:146 _boxes` with `for name, vmid, node, windows in s["boxes"]`.
- Every box was already built: `comp/estate-state.json` listed 14 resources (engine_template 3440, goldens 3450/3451/3452, engine, 6 team boxes, 3 bridges) before reclaim.
- Auto-reclaim `run-64e33d5e` (destroy, ref `prep-snapshot`) succeeded rc=0 23:18:34→23:22:31: `[estate] ok — destroyed 14`, incl. `destroyed golden golden-win02/web01/db01` and `destroyed engine_template engine-template` (`run-64e33d5e/run.log:63-71`).
- Same comp re-deployed 4 min later as **run-b484bcfd** (its own attempt, see that file).

## What happened
The deploy ran clean through phase 7 (domains/final) in ~47 min and entered phase 8 seed. tz-base snapshots and the 6-box `tz-ready` snapshot sequence completed, then `record_fingerprint` was called as the last step of the prepared-restore point. `prepared/fingerprint.py:_boxes` still unpacks `s["boxes"]` as 4-tuples; the spec now hands it 5-tuples, so the process raised `ValueError` at line 146. Nothing caught it: the driver exited rc=1 with a traceback, no cleanup of its own. The dashboard then submitted an automatic full `destroy-competition.py`, which verified and destroyed all 14 resources — including the engine template and the three goldens that had taken ~40 min of the run to build. The retry (`run-b484bcfd`) re-created engine_template at 23:37:38 and the goldens at 23:53:14, i.e. it paid the whole template cost again. The reclaim's verification pass also reported four *other* VMs of the same comp left untouched because they belong to a different run (`run-64e33d5e/run.log:75-78`: engine-template 1140, goldens 1150/1151/1152) — so a second, orphaned scrim-one-light estate was live on the cluster at that moment.

## Findings
- [engine] Deterministic crash in `prepared/fingerprint.py:146` (`_boxes` unpacks 4 values, spec supplies 5) makes phase 8 unrecoverable after the entire range, goldens included, is built. `run.log:3943`; fix is a tuple-shape change in `prepared/fingerprint.py` + `spec()`.
- [engine] The fingerprint failure has no guard and no partial-state handling: the deploy dies *after* `tz-ready` snapshots, so `--from-phase 8` resume is the only recovery and the dashboard never offers it (DB `error=null`). `run.log:3923,3943`.
- [engine]/[known-issues] Accepts the dashboard's full-destroy reclaim and destroys freshly built goldens + engine template (`run-64e33d5e/run.log:63-71`), confirming "A failed deploy's reclaim throws away the templates it built". A `--teams-only` reclaim would have preserved 3440/3450-3452; the retry rebuilt them (`run-b484bcfd/comp/estate-state.json` templates at 23:37:38 / 23:53:14).
- [engine] Teardown verification proves a second live estate of the same comp belongs to a different run and leaves it (`run-64e33d5e/run.log:75-78`) — correct refusal, but it is also the only record that engine-template 1140 / goldens 1150-1152 were leaked VMs, since no dashboard run owns them.
- [dashboard] Failed run stores `error=null`; the ValueError, the failing phase and the auto-reclaim link exist only in `run.log` and the `auto_reclaim_run` field of the second lifecycle event (DB `events` seq 11-12). Operator must open the log to learn what broke.
- [dashboard] The auto-reclaim is recorded as a separate `destroy` run row (`run-64e33d5e`) but the failed deploy row does not link to it in any queryable column — only inside the event payload.

## Loose ends
- Why `s["boxes"]` became 5-tuples is not visible in this run; the spec writer is in the same worktree (`engine/prepared/`), so this is a same-rev inconsistency, not a stale checkout. Worth a unit test on the spec/consumer pair.
- The four "DIFFERENT run" VMs (1140, 1150-1152) match the vmids the 11-23 deploy of this comp later used; I could not identify the run that created them, so their leak age is unproven.

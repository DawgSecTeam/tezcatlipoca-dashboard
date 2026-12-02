# run-e6ac9353 — scrim-one-light / deploy (failed, rc=1, 2026-11-17 16:49)

**One line:** A 13-second fail-fast: every range check passed, but the profile's default engine address 10.0.0.252 was already answered by a running guest, so preflight refused the deploy before cloning anything.

## Facts
- engine `prep-snapshot` @ `6a9075572774`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 2 teams (152,153); `scoring_vmid=3300`; **no `--engine-mgmt-ip` on the command**, so the profile default 10.0.0.252 was used (`run.log:2,11`).
- DB: created 16:49:37 → ended 16:49:52 = **13 s**; rc=1; stage empty; estate 0 resources, `last_phase=0`.
- Checks that passed (`run.log:12-20`): 2 box templates carry cloud-init, all 3 box templates resolve, engine template vmid 3440 and goldens 3450/3451/3452 "kept for reuse (rebuilt only on hash drift)", engine vmid 3300 + team vmids + bridges free, datastore 1217 GB free vs ~410 GB, vmbr0 present.
- Exit path (`run.log:21,23`): `ERROR: static engine mgmt IP 10.0.0.252 is already answered by a running guest (1420 (quotient-engine on proxmox)). Pick another TEZ_ENGINE_MGMT_IP (or set it to '' for DHCP). The management network is shared across nodes, so a guest on ANY node counts.` … `[dashboard] failed rc=1`.
- This is the first of three scrim-one-light deploy attempts in 12 minutes: run-f49df7ec (16:51, explicit 10.0.0.254, cancelled) and run-f77e1007 (17:01, 10.0.0.254, failed at golden build).
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-17/run-e6ac9353/`; paths below are run-relative.

## What happened
The operator queued a deploy without an engine-mgmt override. The engine printed its target, reused the existing engine template and three goldens, verified the datastore and bridge, and then its address check found a running `quotient-engine` (vmid 1420) already answering 10.0.0.252 and refused. No clone, bridge or VM was created. The next attempt two minutes later passed `--engine-mgmt-ip 10.0.0.254` explicitly.

## Findings
- [engine] The static-IP collision check works and fails closed — it names the occupying guest and the remedy, and stops before any resource is created (`run.log:38`); this is the good path, contrasting with run-d16e88f2's `UNVERIFIED ... proceeding`.
- [dashboard] The deploy form/profile silently supplies 10.0.0.252 as the default engine address and the queue does not reconcile it with ranges already running on the same shared management network; two concurrent ranges cannot both take the default (`run.log:2` has no IP flag, `run.log:28` shows it used).
- [engine] There is no allocation or "pick a free address" step: the fix is an operator-supplied flag, as run-f49df7ec/run-f77e1007 show (`run-f49df7ec/run.log:2`).
- [comp:scrim-one-light] The template/golden set (3440, 3450-3452) was carried over from earlier deploys as "kept for reuse", so a competition edit between runs only takes effect on golden hash drift (`run.log:31-34`).

## Loose ends
- Whether vmid 1420 belonged to another live range or a stale engine; the preflight reports it as running, but no ownership tag is printed.
- No `stage` is recorded for this run; the failure is visible only in the log line.

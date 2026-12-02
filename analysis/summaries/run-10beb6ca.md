# run-10beb6ca — snap-trial-c2 / redeploy (succeeded, rc=0, 2026-11-16 16:11:35 local)

**One line:** `--mode prepared --teams 1` rollback of the 1-box snap-trial-c2 range in workspace `run-534ed5ca` (estate run `run-eb47dcd8`); 3 VMs reset, 112 s, nothing unusual except that red was never held.

## Facts
- Driver + rev: `redeploy-competition.py --comp-dir …/runs/run-534ed5ca/comp --yes --mode prepared --teams 1`, engine `origin/prep-snapshot @ efefb47afe88` (`run.log:1-2`). DB: stage `redeploy`, 16:11:36 → 16:13:28 (112 s), rc=0, params `mode: prepared`, `teams: "1"`.
- Banner `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd engine-mgmt=10.0.0.254` (no `tpl=`) (`run.log:6`).
- 1/1 box `team1/web01 vmid 1710 192.168.151.4 [snapshots: tz-base, tz-ready] [tags: comp-snap-trial-c2, run-eb47dcd8, tezcatlipoca]` (`run.log:11`).
- Rollback 3 VMs (`team1-web01`, `red01`, `engine`); `192.168.151.4 reachable`; `http://10.0.0.254/api/login responded (after 6 attempt(s))` (`run.log:14-21`).
- Exit path (`run.log:23-34`): `Prepared: 3 VM(s) reset to the built-but-unarmed state.` → `Redeployed 1 box(es) in mode 'prepared'` → `Scoreboard: http://10.0.0.254` → `[dashboard] succeeded rc=0`.

## What happened
Byte-for-byte the same shape as `run-080066d4` three days earlier, only on a `-c2` competition whose resolved mgmt IP (10.0.0.254) matches the probed one. The box, red01 and the engine were rolled back to `tz-ready`, the scoreboard was polled 6 times, and the driver printed the re-arm hint and stopped.

## Findings
- [engine] Same 1-box snapshot vmid (`1710`) and same team subnet address (`192.168.151.4`) as `run-080066d4/run.log:11` — snap-trial and snap-trial-c2 place on the identical vmid/IP, so the two are mutually exclusive ranges on one node; nothing in this log says the other one was down.
- [engine] No red01 hold lines (`tlaloc.service stopped and disabled`, C2 reconcile) as in `run-04efb6db/run.log:37-38`; "built-but-unarmed" is asserted by the message only (`run.log:23`).
- [engine] Fingerprint/rollback-drift check produced no output — silent on success (fails loudly in `run-11fe6541/run.log:45-46`).
- [dashboard] Banner prints `engine-mgmt` but the destroy runs print `tpl=955` too — the redeploy banner omits the template id, so a stale `template_vm_id` cannot be spotted from a redeploy log (AGENTS §preflight calls this a hard-fail trap).

## Loose ends
Whether red01's `tlaloc.service` was actually disabled at `tz-ready` rollback time (the snapshot may carry it disabled) — unprovable from this log.

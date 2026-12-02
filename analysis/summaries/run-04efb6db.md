# run-04efb6db — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-23 14:53:29 local)

**One line:** `--mode prepared` snapshot rollback of the 2-team / 6-box scrim-one-light range in workspace `run-4e8b3eca` (estate run `run-c5625d98`); 8 VMs rolled back to `tz-ready`, range left held, 592 s.

## Facts
- Driver + rev: `redeploy-competition.py --comp-dir …/runs/run-4e8b3eca/comp --yes --mode prepared`, engine `origin/fix/scrim-core-2h @ 78512ca24dd2` (`run.log:1-2`) — the same commit as the current `tezcatlipoca-engine` HEAD (`git log -1` = `78512ca blue lanes: --blue-concurrency …`).
- DB: stage `redeploy`, 14:53:31 → 15:03:23 (592 s), rc=0. Banner `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd engine-mgmt=10.0.0.254` — note: **no `tpl=`** in the redeploy banner, unlike every destroy banner (`run.log:6`).
- 6/6 boxes selected, `team1/{win02,web01,db01}` vmid 1720-1722 on 192.168.152.x, `team2/*` 1730-1732 on 192.168.153.x, each with `[snapshots: tz-base, tz-ready]` (`run.log:11-16`).
- Rollback: "rolling 8 VM(s) back to 'tz-ready'" = 6 boxes + red01 + engine (`run.log:19-27`).
- Readiness: 6 team IPs reachable via gateway; `http://10.0.0.254/api/login responded (after 14 attempt(s))` (`run.log:28-36`).
- Exit path (`run.log:37-45`):
  ```
    red01       : tlaloc.service stopped and disabled — the range is held
    red01       : C2 listeners reconciled onto the main server
    Prepared: 8 VM(s) reset to the built-but-unarmed state. Re-arm with:
        python3 competition-ops.py start --comp-dir …/run-4e8b3eca/comp
  ```

## What happened
A prepared redeploy: roll every box plus red01 and the engine back to `tz-ready`, wait for SSH and the scoreboard API, then disarm red (stop+disable `tlaloc.service`, move C2 listeners onto the main server) so the range waits for an explicit `start`. No gate line was printed for the rollback-fingerprint check — compare `run-11fe6541/run.log:45-46`, where that same check fires.

## Findings
- [engine] `tz-ready` fingerprint gate is **silent on success** (`run.log:19-45` shows no `boxes.*: at-snapshot=… after-rollback=…` line); from this log there is no positive evidence the check ran, only that it did not complain. The failure path exists in `redeploy/redeploy_reset_ops.py:201` + `prepared/fingerprint.py:294`.
- [engine] The prepared reset does hold the range (`tlaloc.service stopped and disabled — the range is held`, `run.log:37`) — this step is missing from the older `prep-snapshot` redeploys `run-080066d4` and `run-10beb6ca`.
- [engine] team2 VMs print as `153-win02/153-web01/153-db01` in the rollback list while the selection table calls them `team2/win02` etc (`run.log:14-16` vs `:23-25`) — two naming schemes in one operation's output; same shape in `run-0f3d3223/run.log:32-37`.
- [dashboard] Redeploy/destroy driver stdout carries **no wall-clock timestamps** anywhere in the file, so a 592 s run cannot be phased from the log — only the DB gives start/end. (Scrim logs do timestamp; see `run-14863ffc`.)

## Loose ends
Whether the 592 s was mostly the 14 scoreboard polls or the rollbacks — unprovable without timestamps. The estate this rolled back belongs to workspace `run-4e8b3eca`, whose own run row is outside this batch.

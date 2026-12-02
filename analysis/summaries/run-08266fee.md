# run-08266fee — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 20:26:53 local)

**One line:** Resume of CDE-2026 from phase 1 refused in 2.5 s by the engine's cross-host ownership guard — the state doc's engine vmid (1278) does not match the estate this run targets (engine vmid 1000).

## Facts
- Driver + rev: `create-competition.py --comp-dir …/runs/run-4f8dce5f/comp --competition cde-2026 --from-phase 1 --yes --teams 2`, engine `origin/main @ 200b3d9be8ba` (`run.log:1-2`). DB: action `resume_deploy`, stage empty, 20:26:55 → 20:26:58 (2.5 s), rc=1, `error` NULL, log 982 B.
- DB params: `scoring_vmid: 1278`, `team_identifiers: "127,128"`, `engine_mgmt_ip: "10.0.0.251"`, `teams: 2`.
- Effective target printed: `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.252` (`run.log:11`) — differs from the submitted params (`10.0.0.251`, vmid 1278).
- Exit path (`run.log:5-14`):
  ```
  Reusing existing competition 'cde-2026'.
    ERROR: CDE-2026's state was written by a deploy against another host (engine vmid 1278);
    this run targets https://10.0.0.150:8006 (engine vmid 1000). Its recorded VMs are not on
    this host, so nothing here could own or reclaim them. Destroy this competition from the
    workspace that deployed it: python3 destroy-competition.py --competition CDE-2026 --yes
  [dashboard] failed rc=1
  ```

## What happened
"Reusing existing competition" — the state document in `run-4f8dce5f/comp` was written by a deploy whose engine vmid was 1278; the profile this worktree resolved carries engine vmid 1000 and `engine-mgmt=10.0.0.252`, so the guard refused to touch anything and exited immediately. No VM was created, stopped or destroyed; the DB `error` field stayed NULL so the queue's failure surface is only `run.log:12`.

## Findings
- [engine] Guard message says "another host" while showing the **same** endpoint (`https://10.0.0.150:8006` on both sides) — the discriminator is the engine vmid, not the host; and the fix it prescribes (`--competition CDE-2026`) uses a flag the dashboard never passes (everything here is `--comp-dir`) (`run.log:12`).
- [dashboard] Submitted params (`scoring_vmid 1278`, `engine_mgmt_ip 10.0.0.251`) vs resolved (`10.0.0.252`, engine vmid 1000): the queue accepted and started a `resume_deploy` whose identity did not match the state doc, instead of refusing at submit — the collision was provable before spawn.
- [dashboard] A failed resume here got **no auto-reclaim**: unlike `run-017cac40` (params `reason: "auto-reclaim after run-2bb18c7f failed (rc=1)"`) and `run-1a114c1b`, this dir contains only `run.log` and no destroy companion is referenced.
- [dashboard] DB `error` is NULL and `stage` empty for a 2.5 s rc=1 run — a list view shows "failed" with no cause (`runs` row; cause only in `run.log`).
- [comp:cde-2026] Estate identity drift: state says `CDE-2026`, DB `comp_id` says `cde-2026` (`run.log:5,11-12` vs the row).

## Loose ends
Which workspace actually owns engine vmid 1278, and whether those VMs are still live — this run never enumerated them. Cross-ref (other batch): `run-1a114c1b/run.log:39-40` saw `comp-cde-2026;run-808cfc2c` still on the node 11-17.

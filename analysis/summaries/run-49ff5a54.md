# run-49ff5a54 — scrim-one / deploy (failed, rc=1, 2026-11-24 06:11)

**One line:** a full 7-box scrim-one range built through phase 7, then `plant_assume_breach` died in the C2 payload freeze (Python 3.14 TypeError) and the auto-reclaim destroyed the range, keeping its templates.

## Facts
- engine `origin/prep-snapshot` @ a89c0faf6d6b; endpoint https://10.0.0.150:8006, node proxmox, datastore hdd, tpl 955, engine-mgmt 10.0.0.253; teams 1, scoring-vmid 3320, team id 158 (subnet 192.168.158.0/24).
- duration 83.1 min (06:11:08 → 07:34:13). Phase ops from `.deploy-timings.jsonl`: phase 4 bootstrap_windows 615 s, phase 7 domain_adds 147 s, phase 7 domains 307 s, phase 7 red_prepare 1108 s, final nakon 33 s; walls fail at phase 7/8 `domains_and_final`.
- 7 team boxes (dc01, win02, web01, mail01, db01, splunk01, fw01) + engine + 3 bridges. engine id inside the workspace is run-5e3ed6c6, not the dashboard id.
- exit path (`run.log:3930-3940`):
```
RuntimeError: c2-prep (payload freeze) failed: ... TypeError: Metaclasses with custom tp_new are not supported.
[dashboard] failed rc=1
[dashboard] auto-reclaim destroy submitted: run-82d23a2d
```

## What happened
The range built end to end: goldens at 3470-3475 and engine template 3460 (kept for reuse from the workspace), all seven team boxes cloned, pfSense fw01 bootstrapped and in-path cutover verified, AD domain adds and final disruption pass applied. Phase 7 then entered red prep and spent 18.5 min (`red_prepare` 1108 s) freezing the Mythic payload matrix; that step raised a Python 3.14 `TypeError: Metaclasses with custom tp_new are not supported` from the payload importer. The dashboard logged failure, then submitted an auto-reclaim destroy (`run-82d23a2d`, `--teams-only`), which force-stopped and removed the 7 team boxes, the engine and vmbr158/vmbrW158/vmbrR5e3ed6c6 — and explicitly kept the 6 goldens + engine template for the next run.

## Findings
- [tlaloc] The payload freeze (`tlaloc_ops.plant_assume_breach` → c2-prep) breaks on the host's Python 3.14: `TypeError: Metaclasses with custom tp_new are not supported` raised inside importlib while importing a payload module. The deploy spent 18.5 min to reach it and lost the whole range. Evidence: `run.log:3930-3935`, `engine/red/tlaloc_ops.py:704` (traceback), `/usr/lib64/python3.14/...`.
- [engine] The auto-reclaim is now `destroy-competition.py --teams-only` and prints "templates kept for THIS competition's next run" for all 7 templates — this **contradicts** `known-issues: A failed deploy's reclaim throws away the templates it built` (the 2026-11-08 full-destroy behaviour). Evidence: `runs/run-82d23a2d/run.log:2` (command line), `:36-50` (11 destroyed, 7 kept notes).
- [engine] Correct ownership refusal leaves orphans: the reclaim skipped `team1-win02` (1720), `team1-web01` (1721), `team1-db01` (1722) because they carry `comp-scrim-one-light;run-166a1729` — "likely ANOTHER run of this competition ID". They stay on the node and no estate in this workspace records them. Evidence: `runs/run-82d23a2d/run.log:54-56`.
- [engine] The estate document's `resources` list records only the 7 templates; the 11 live objects the destroy removed (team boxes, engine, bridges) are not in it, so a reader of `estate-state.json` cannot see that a range existed. Evidence: `comp/estate-state.json §resources` vs `runs/run-82d23a2d/run.log:36-46`.
- [dashboard] The engine run id (run-5e3ed6c6, used for VM tags, evidence-set names and teardown) does not exist in the dashboard DB — the row is run-49ff5a54 and no column stores the engine id, so no join between a run and its estate/tags/artifacts is possible. Evidence: `comp/estate-state.json §identity`, dashboard.sqlite3 `runs` (no engine_run_id column).
- [dashboard] The failure text is nowhere in the DB (`error` NULL); only `stage=phase 7/8 domains_and_final` survives. Evidence: dashboard.sqlite3 row; `run.log:3940`.
- [dashboard] Evidence capture was degraded for its own reclaim: "scoreboard capture incomplete (1 error(s))" and "red verdict capture failed (RuntimeError: pulling red01's state failed…)". Evidence: `runs/run-82d23a2d/run.log:30,48`.

## Loose ends
- Three VMs of run-166a1729 were already orphaned on the node before this run; whether they belong to a live range or a dead one cannot be proven from here (cross-ref the collision in run-6c69008a).
- The reclaim's own state.json still lists 7 templates as `resources` after the teardown; whether they were re-adopted by run-4b8903eb three hours later is not shown in that run's log excerpt.

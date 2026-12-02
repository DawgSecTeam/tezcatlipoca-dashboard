# run-425e6b8d — cde-2026 / deploy (failed, rc=None, 2026-11-16 18:35)

**One line:** The full 8-phase CDE-2026 deploy built the whole estate and died in the last
step of phase 7 (c3rberus IOC staging: only 6/8 boxes carry a catalog); the dashboard had
already declared it failed 1h36m earlier as an orphan, so nothing reclaimed it and five later
scrims adopted the range it built.

## Facts
- DB row: queued 18:35:08, started 18:35:09 @ `cb8f97d41278` (ref `main`), closed 19:56:55
  state=`failed` **rc=NULL** error=`orphaned: no worker after service restart` (pid 283362).
- Command (`run.log:2`): `create-competition.py --comp-dir runs/run-425e6b8d/comp --competition
  cde-2026 --teams 2 --yes --scoring-vmid 1278 --team-identifiers 127,128 --engine-mgmt-ip
  10.0.0.251 --hold-start`; endpoint `https://10.0.0.150:8006` node=proxmox datastore=hdd tpl=955.
- Engine-side ownership run id = **run-84c0e45d** (`run.log:31`, `comp/estate-state.json §identity`),
  not the dashboard id — two id spaces for one run.
- Phases: 1–6 clean; `[7/8]` entered `run.log:704`; goldens stamped 18:53:08
  (`estate-state.json §resources`), AD promote 19:06, AD accounts/ftp01 joins 19:17–19:19
  (nakon run dirs `…/runs/20261117-0006xx..0019xx`, UTC), then ~2h of c3rberus IOC work;
  last write to run.log 21:32 local (file mtime) = the crash.
- VMs it created: engine 1278 @10.0.0.251, team1 1470–1473 (192.168.127.x), team2 1480–1483
  (192.168.128.x), red01 **1661 @10.0.0.247**; templates reused, not rebuilt
  (engine-template 1418, goldens 1428–1431, `run.log:13–17`).
- Exit path (`run.log:1000–1042`):
  `  c3rberus    : build-all-iocs failed`
  `  c3rberus    : deploy-all-iocs failed; 250 active rows, 6/8 boxes carry a catalog`
  `  [!] Deploy failed during phase 7 of 'CDE-2026'.` / `      Resume with: … --from-phase 7 --yes`
  `RuntimeError: deploy-all-iocs ended failed with only 6/8 catalog-carrying boxes`
- No verdict belongs to this run; the gate table cited below is `run-fa766346`'s scrim.

## What happened
Everything the pipeline owns came up: engine + Quotient, 8 team boxes, both AD forests
(mira-127/128.corp.sus) promoted and ftp01 joined, red01 cloned and sliver C2 healthy
(`run.log:990–996`), tlaloc unit installed and seeded ("seed manifest proves 8 box(es)
planted"). The dashboard service restarted at 19:56:56 and its orphan reconciliation closed
the row as failed while the deploy subprocess kept running to 21:32 — so no finish path ran,
no auto-reclaim ran, and the half-finished range stayed live. Phase 7's c3rberus staging then
threw because IOC build failed and only 6 of 8 catalog-carrying boxes were reached. 9 minutes
later the operator submitted `resume_deploy` run-3ae49703 (21:41→22:18, rc=0) against **this
workspace**, which completed phases 7–8, then five scrims ran in it
(`run-1e99baac` 22:19, `run-8b3462ff` 22:54, `run-571515bf` 23:17, `run-7998e766` 23:27
(cancelled rc=-15), `run-fa766346` 23:57→01:36) — the last one tore the estate down
(`estate-state.json §teardown`: "estate destroyed 12", red01 1661 verified gone).

## Findings
- [engine] Phase 7 kills a 3-hour deploy at its last statement:
  `deploy_lib/phases/final.py:103` → `red/c3rberus_ops.py:636 → :430` raises
  `deploy-all-iocs ended failed with only 6/8 catalog-carrying boxes`; the preceding
  `build-all-iocs failed` is printed but not treated as the cause. Evidence: `run.log:999–1001,1040–1042`.
- [tlaloc] Not a tlaloc failure: tlaloc seeded all 8 boxes and installed `tlaloc.service`
  (not started, `--hold-start`) before c3rberus staging died — `run.log:993–996`.
- [dashboard] Orphan reconciliation lies about liveness: row closed `failed` at 19:56:56
  (`dashboard.log:500`) while the child wrote to `run.log` until 21:32; the service restarted
  again 6 s later (`dashboard.log:501–502`, `orphans_closed=1`).
- [dashboard] `reconcile_orphans` (`dashboard/runner.py:234–255`) never reclaims — auto-reclaim
  is only in the normal finish path (`runner.py:942–943`) — so an orphaned deploy leaves a full
  live estate (11 VMs + 2 bridges) with no owner record and no rc. That orphaned state is what
  made adoption by `run-3ae49703` + 5 scrims possible.
- [dashboard] No `[dashboard] <state> rc=` line in `run.log` at all (only the raw traceback):
  the operator's first surface records nothing about how the run ended.
- [dashboard] Evidence attribution is by **workspace + engine run id**, not by dashboard run:
  `comp/.automated-tests/` holds `run-84c0e45d`, `-run2 … -run5` (5 later scrims) and the only
  verdict here — **NOT READY, 8 pass / 3 fail** (red takedowns 40, restore_reactions 34,
  distinct_tactics 4, windows 4, max_simultaneous_down 4, stalls 0; blue cycles_rc0 0 FAIL,
  restorations 21, injects 0 FAIL, notebook 14, timeouts 4 FAIL; team1 down 162 min, team2 down
  206 min; `INTERACTION.md` of set `run-84c0e45d-run5`) — belongs to **run-fa766346**
  (rev `8c250ccda544`, `dashboard.log:528`). Nothing inside this run dir names that run.
- [dashboard] `comp/estate-state.json` in a crashed deploy's dir is **not** that deploy's state:
  it was rewritten 2026-11-17 01:36 by run-fa766346's teardown, so the digest's
  `last_phase=8` proves the *resume* finished, not this run.
- [engine] `resize_red_disk` accepted 58G against a 60G target (`run.log:991`: "red01 disk 15G
  -> 58G (target 60G)") via the 0.9× tolerance at `red/tlaloc_ops.py:1189`.
- [engine] Preflight could not prove either pinned IP: "engine mgmt IP 10.0.0.251 — UNVERIFIED"
  and "red01 IP 10.0.0.247 — UNVERIFIED (137 testing-nix, 148 example, 165 VM 165, 223
  openharmony-testimg)" (`run.log:25–26`) — agentless guests on the shared node defeat the IP
  collision gate; `red01_vmid 1661 / red01_ip 10.0.0.247` come from `comp/Compfile`.
- [engine] Template-reuse preflight worked as designed (`run.log:13–17`, tags re-stamped at :31),
  which **contradicts** `known-issues: A failed deploy's reclaim throws away the templates it
  built` for this lineage: no reclaim ran here, and the same vmids were reused by run-2cd2e47c.
- [dashboard] Ops relocated every run dir mid-analysis (Dec 1 03:31): this tree is now
  `/home/hna/tez-run-archive/2026-11-16/run-425e6b8d/`; DB `run_dir` was rewritten to match, but
  paths *inside* `estate-state.json §teardown` still point at the old `tez-dashboard-data/runs`.

## Loose ends
- Which 2 of the 8 boxes lacked a catalog: c3rberus's own `deploy-all-iocs` per-box output is
  not in `run.log` (only the counts); the `red-c3rberus/` dirs in this workspace belong to the
  later scrims, not to this crash.
- Why the dashboard service restarted twice within 6 s at 19:56:56/19:57:02, and whether the
  deploy child survived only because it was in its own process group.
- Whether `estate destroyed 12` (run-fa766346 teardown) included goldens 1428–1431 / template
  1418, or `--keep-templates` (set in every `run-84c0e45d-run*/run.json`) left them on the node.

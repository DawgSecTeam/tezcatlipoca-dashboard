# run-2a86fd1f — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 20:41)

**One line:** A resume that never touched a VM: preflight refused because the shared workspace's
estate document said the range's engine was vmid 1000 while this run targeted engine vmid 1278 —
a one-second ownership refusal in the middle of a burst of the same bounce.

## Facts
- engine `origin/main` @ `200b3d9be8ba` (`analysis/digests/run-2a86fd1f.md:3`); log
  `/home/hna/tez-dashboard-data/runs/run-2a86fd1f/run.log` (1 KB, whole file 14 lines, no comp
  copy, no evidence tree).
- cmd: `create-competition.py --comp-dir .../run-4f8dce5f/comp --competition cde-2026
  --from-phase 1 --yes --teams 2 --scoring-vmid 1278 --team-identifiers 127,128
  --engine-mgmt-ip 10.0.0.251` (run.log:2) — note `--from-phase 1`, unlike the phase-7 resumes in
  this batch.
- Target banner: `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955
  engine-mgmt=10.0.0.251` (run.log:11), then `Reusing existing competition 'cde-2026'`.
- Window 20:41:20 → 20:41:21 ≈ 1 s (`dashboard.log`): refused before any phase printed.
- Exit path (run.log:12, ≤5 lines quoted):
  `ERROR: CDE-2026's state was written by a deploy against another host (engine vmid 1000); this
  run targets https://10.0.0.150:8006 (engine vmid 1278). Its recorded VMs are not on this host, so
  nothing here could own or reclaim them. Destroy this competition from the workspace that deployed it.`

## What happened
The engine's ownership guard compared the state document's recorded engine vmid with the one this
invocation resolved for the target endpoint and refused to run, on the sound grounds that a
teardown from here would be unable to own those VMs. Nothing was created, changed, or destroyed.
The mirror image of the same refusal had hit 15 minutes earlier in this workspace: run-08266fee
(20:26) logged "state … (engine vmid 1278); this run targets … (engine vmid 1000)"
(`/home/hna/tez-dashboard-data/runs/run-08266fee/run.log:12`). Two resumes of one comp, 15 min
apart, were pointed at **different** engine vmids, each seeing the other's write. The rest of the
burst shows the guard being routed around rather than resolved: run-885700eb (20:29) and
run-ffc3e740 (20:33) were refused for a plain vmid collision
("engine template vmid 1140, golden vmid 1150 (ad01) … already on node 'proxmox'"), run-5069a3bd
(20:54) was refused for `--from-phase 7` against a state doc recording **phase 0**, and from
run-f9b92d32 (21:00) on every attempt added `--force-from-phase` — including my run-1f59bd06
(21:31).

## Findings
- [dashboard] The runner supplied alternating `--scoring-vmid`/engine identity to successive
  resumes of the same workspace (1278 here vs 1000 in run-08266fee) — the refusal loop is a
  parameter-drift bug in the resume submission, not an engine defect. Evidence: this run.log:2+12
  and run-08266fee run.log:12.
- [engine] The ownership guard is doing its job: it refuses, names both vmids, and tells the
  operator which workspace owns the estate (run.log:12). That is the correct behaviour and it is
  what AGENTS.md's tag/ownership rule requires — but it means the recorded state doc is now
  un-reclaimable from this workspace.
- [dashboard] Infra behind a refused resume is orphaned-by-identity, not leaked-by-crash: the
  cde-2026 range stayed up and owned by whichever workspace's engine vmid the state named
  (`grep run-2a86fd1f dashboard.log` shows no auto-reclaim).
- [comp:cde-2026] The state document for `run-4f8dce5f/comp` carries a single
  `identity.run_id`/engine vmid that the last writer wins; today it reads `run-9b5c556a` with
  `scoring_vm_id: 1278` at `https://10.0.0.150:8006` (§identity, §teardown — that workspace's
  `estate-state.json`, last written 2026-11-14 01:29 by a full teardown "destroyed 12"). Several
  runs, one mutable identity.

## Loose ends
- Where the `engine vmid 1000` write came from: run-9b5c556a appears in no `dashboard.log` line and
  has no run dir under `runs/`, so it looks like a direct/manual driver run against this workspace
  — which would make manual runs an unlogged source of identity churn. Unprovable from this run.
- Whether `--force-from-phase` (used by the next resume) should have been refused by this same
  guard; from this run's log alone, the guard protects the plain resume only.

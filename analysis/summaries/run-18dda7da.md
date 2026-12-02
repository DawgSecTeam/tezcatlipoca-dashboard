# run-18dda7da — sliver-practice-4box / deploy (failed, rc=1, 2026-11-15 11:53)

**One line:** Deploy refused in 3 s at preflight because another run's live range already holds this comp's whole vmid block (1850-1853 + vmbr165).

## Facts
- engine `origin/main` @ 0861d161ba79; 1 team (identifier 165), scoring vmid 2700, mgmt 10.0.0.253; params `start_after_deploy: false`
- duration 3 s (11:53:12 -> 11:53:15); nothing deployed — estate `resources: []`, `run.last_phase: 0`, no teardown
- exit path (run.log:19, duplicated as the only block):
  `ERROR: this competition's infrastructure collides with VMs/bridges already on node 'proxmox' … team vmid 1850 (team1/dc01), 1851 (team1/win01), 1852 (team1/web01), 1853 (team1/db01), bridge vmbr165`
  `[dashboard] failed rc=1` (run.log:21)
- preflight did resolve the comp's own templates (engine-template 2840, goldens 2850-2853 "kept for reuse")
- DB row: state=failed, rc=1, `error` NULL, stage empty

## What happened
The dashboard reused the existing workspace, minted nothing, and the engine's preflight listed the colliding vmid/bridge set before any clone. The error text is explicit that the colliding VMs carry the comp tag but not this run's run-id tag — i.e. a different workspace's run of the same competition — and instructs destroying from the owning workspace, never from here.
The vmids collide because the block is deterministic: same `--scoring-vmid 2700 --team-identifiers 165` always yields team 1850-1853 and bridge vmbr165. The same block was destroyed for a previous range on 11-12 by run-1c12fe61 ("Pre-stopped team1-* 1850-1853"), and a later run's destroy still sees vmid 1852 tagged `comp-sliver-practice-4box;run-4c4a9507` on 11-16 — so the live/leftover range belonged to yet another run of this comp.

## Findings
- [engine] vmid/bridge allocation is a pure function of (scoring-vmid, team-identifier), so two ranges of one comp can never coexist; the refusal is correct but leaves the operator no path forward except a CLI destroy in another session. Evidence: run.log:19.
- [dashboard] It queued a deploy for a competition whose range was already live, recorded `failed`, and stored no reason: `error` is NULL in the runs row (dashboard/runner.py:903-913 sets error only when the worker raises), so the UI shows "failed" with no cause; 104 of 105 failed rows in dashboard.sqlite3 have error NULL.
- nothing notable in the deploy itself: the fast preflight refusal is the right behaviour and touched no VM.

## Loose ends
- The owning run (tag `run-4c4a9507`) has no `runs` row in dashboard.sqlite3, so the dashboard could not see the range it collided with. Evidence: run-28e04d7c/run.log:37.
- run-1c12fe61 destroyed exactly vmids 1850-1853 on 11-12 and reported the estate clean, yet the same block was occupied on 11-15; cannot tell from these two dirs whether a tag/estate miss or a re-deploy rebuilt it.

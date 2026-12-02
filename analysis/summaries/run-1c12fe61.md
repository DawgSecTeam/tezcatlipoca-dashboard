# run-1c12fe61 — sliver-practice-4box / destroy (succeeded, rc=0, 2026-11-12 01:03)

**One line:** Full teardown of the sliver-practice-4box range (12 resources incl. goldens and engine template); red verdict capture failed, so the range's red evidence was never collected.

## Facts
- engine `origin/main` @ 242bb9b3dd90; destroy targets another run's workspace: `--comp-dir …/runs/run-bd3e4485/comp`, teams=2 in params; range id in the estate was `run-654f32de` (bridge vmbrR654f32de)
- destroyed 12: team1-dc01/win01/web01/db01 (vmid 1850-1853 pre-stopped), golden-dc01/win01/web01/db01, engine quotient-engine, engine_template engine-template, bridges vmbr165 + vmbrR654f32de; red01 vmid 2680
- duration 92 s (01:03:30 -> 01:05:02); verification: "estate clean for this ownership set"
- exit path: `Infrastructure for 'sliver-practice-4box' destroyed; estate verified clean.` / `[dashboard] succeeded rc=0` (run.log:51-54)
- warning: `WARNING: red verdict capture failed (RuntimeError: pulling red01's state failed: … tar: /var/lib/tlaloc: Cannot open: No such file or directory)` (run.log:40)
- this run dir has no `comp/` and no estate doc of its own; the target workspace did

## What happened
Pre-stop found the four team VMs by vmid and stopped them, then the estate walk destroyed the boxes, all four goldens, the engine template, the engine and both bridges — a full destroy, no `--teams-only`, so the next deploy of this comp rebuilds its templates.
Before destroying red01 the teardown asked tlaloc for its verdict over SSH; the box had no `/var/lib/tlaloc`, so the tar failed and the capture was skipped with a warning, and the box was destroyed anyway. The step still reported ok.

## Findings
- [engine] Teardown's red capture assumes tlaloc on every red01: `teardown/steps.py:177` calls `tlaloc_ops.destroy_tlaloc_red` unconditionally, and this Compfile sets no `red.engine` (v1/badauto default), so the warning is expected noise here — yet it is indistinguishable from real loss. Evidence: run.log:40 + comp/Compfile (no red.engine line).
- [engine] The destructive step reports `ok` after losing the red artefacts: `[red01] ok — destroyed red01 vmid 2680` (run.log:15) while the capture above failed. Evidence: run.log:14-15.
- [dashboard] A destroy run keeps no copy of the workspace it destroyed (`has_comp: false`): the run dir cannot answer which range it tore down without the `_destroy_comp_dir` param in sqlite. Evidence: run params in dashboard.sqlite3, run.log:1.
- [dashboard] **The run record and the log disagree on team count**: `run.log:12` reports `Teams : 1` while the DB row's `params.teams` is `2`. A destroy that operated on a different shape than the queue believes is the kind of mismatch that makes a per-run tally unusable.
- [dashboard, post-archive] This row's `params._destroy_comp_dir` now resolves to `/home/hna/tez-run-archive/2026-11-12/run-bd3e4485/comp` (the archive rewrite). That is correct for reading history, but it is exactly why the retirement gate must stay absolute: a `verify`/`destroy`/`redeploy` submitted against this range must be refused as *retired* before any driver touches an archived workspace.
- nothing else notable — the teardown itself verifies clean and lists what it kept/destroyed.

## Loose ends
- This is a full destroy (templates gone) while the automatic reclaims in this batch are teams-only; if the difference is intentional, no flag in the run record says which policy ran, only the absence of `--teams-only` in run.log:1.

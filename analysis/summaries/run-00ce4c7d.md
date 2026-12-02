# run-00ce4c7d — tiny-linux / destroy (succeeded, rc=0, 2026-11-24 09:34:24 local)

**One line:** Operator-acknowledged FULL teardown of the tiny-linux range deployed under workspace `run-6b88102d` (estate run id `run-e6581a72`); 6 estate objects destroyed, estate verified clean in 41 s.

## Facts
- Driver + rev: `destroy-competition.py --comp-dir …/runs/run-6b88102d/comp --yes`, engine `origin/prep-snapshot @ 5142f200b2e1` (`run.log:1-2`). DB: stage `teardown`, created 09:34:24 → ended 09:35:07, rc=0, no `reason` in params (operator-submitted).
- Target: `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.252`; 1 team, 1 box `lnx01 — base-ubuntu24.04`; Mode FULL (templates destroyed) (`run.log:10-15`).
- Ownership set `['comp-tiny-linux','run-e6581a72','tezcatlipoca']` (`run.log:20`); red01 verdict capture at 10.0.0.247, red01 destroyed vmid 3540 (`run.log:36-38`).
- Artifacts: `absent=1, failed=0, ok=5, skipped=3 (files=6)` → `~/.tezcatlipoca/automated-tests/comp/run-e6581a72` (`run.log:32-34`). No `Verdict` line → this was not a scrim range.
- Exit path (`run.log:59-64`):
  ```
    estate clean for this ownership set.
  Infrastructure for 'tiny-linux' destroyed; estate verified clean.
  Competition files preserved at competitions/tiny-linux/
  [dashboard] succeeded rc=0
  ```
- Five VMs left running because they belong to a *different* run of the same comp id: 1410 / 1570 / 1580 / 1420 / 1560 (`run.log:54-58`).

## What happened
Collection-first teardown. Portal console user `tezcon-tiny-linux-run-e6581a72@pve` removed, engine scoreboard capture warned (1 error), 6 artifact files collected, then red01's tlaloc was stopped, its verdict captured and the VM destroyed. Pre-stop skipped vmid 1410 (another run's box), stopped the run's own team1-lnx01 1790, then destroyed in tier order: team box, golden, engine, engine-template, bridges vmbr159 + vmbrRe6581a72.

## Findings
- [engine] Teardown's own scoreboard capture returns a null body per team and is only a warning: `WARNING: scoreboard capture incomplete (1 error(s)) … services/1: empty response body (null)` (`run.log:25-26`, evidence `…/run-6b88102d/comp/evidence/event-final-20261124-093426.json`). Identical line in `run-017cac40/run.log:25-26` and doubled in `run-1a114c1b/run.log:26-29` — recurring signature; `[engine_capture] ok` still reports success, so a null scoreboard never fails or clearly marks the evidence.
- [engine] Tag/ownership guard behaved as designed — refused to pre-stop vmid 1410 carrying `run-e0309a7d` (`run.log:39`, `:54-58`), per AGENTS §run-ownership.
- [dashboard] This run dir holds only `run.log`; every artifact path in it points into `run-6b88102d/comp/…`. A destroy/redeploy job's evidence is unreachable from its own page (no `comp/`, no `evidence/` here).
- [tlaloc] Nothing in this log shows a tlaloc fault — `[red01] ok — destroyed red01 vmid 3540` (`run.log:36-38`).

## Loose ends
Five live tiny-linux VMs of run `e0309a7d` were still on the node at 09:35 (`run.log:54-58`); whether a later run reclaimed them is not visible in this dir. Related: `run-172268e7` redeployed this same comp dir 6 minutes earlier.

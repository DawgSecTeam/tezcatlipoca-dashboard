# run-000e0ff2 — scrim-one-light / deploy (failed, rc=1, 2026-11-23 19:55)

**One line:** 9-second deploy that died in preflight on the engine mgmt-IP collision gate (10.0.0.252 answered by a live engine on proxmox); nothing was built, nothing was destroyed.

## Facts
- engine ref `fix/scrim-core-2h` @ `78512ca2` (`run.log:18`); endpoint https://10.0.0.150:8006, node proxmox, datastore hdd, base tpl 955, engine-mgmt 10.0.0.252 (`run.log:28`).
- DB params: teams=2, team_identifiers=152,153, **scoring_vmid=None, engine_mgmt_ip=None** → driver command line carried no `--engine-mgmt-ip` (`run.log:19`); default vmid band engine 1000 / engine-template 1140 / goldens 1150–1152.
- Timeline: created 19:55:14, started 19:55:15, ended 19:55:24 (9 s). 3 lifecycle events only (queued/running/failed) — **no phase events, `stage=""`**; the deploy never reached `[1/8]`.
- Preflight sequence (all `run.log:29-37`): 2 box templates carry cloud-init; 3 templates resolve + base 955 present; 1140/1150/1151/1152 "hold this competition's template — kept for reuse (rebuilt only on hash drift)"; vmids/bridges free; datastore 1176 GB free vs ~410 GB needed; vmbr0 exists → then the ERROR.
- Estate doc `comp/estate-state.json`: `identity.run_id=run-74e25b91` (a *different* run), `run.last_phase=0`, `resources=[]`, no teardown. Secrets: `comp/estate-state.json §secrets`.
- Exit path (`run.log:38-40`):
  > ERROR: static engine mgmt IP 10.0.0.252 is already answered by a running guest (1420 (quotient-engine on proxmox)). Pick another TEZ_ENGINE_MGMT_IP (or set it to '' for DHCP).
  > [dashboard] failed rc=1
- No auto-reclaim line, no evidence tree, dir 72 KB → **no VMs left behind by this run**.

## What happened
The dashboard cut a worktree at `fix/scrim-core-2h` and ran a held-start deploy of scrim-one-light for 2 teams. The workspace's `estate-state.json` still carried another run's identity (run-74e25b91) and the node already held that run's adopted templates at 1140/1150–1152, which preflight correctly chose to reuse instead of rebuild. Everything up to the address checks passed; `engine_mgmt_ip_gate` then found a *live* guest (vmid 1420, "quotient-engine on proxmox") answering 10.0.0.252 and refused with a message naming the taker and the fix. Exit 1, nothing created, nothing reclaimed.

## Findings
- [engine] The collision refusal is correct and well-formed — it names the occupying guest and the remedy, and it is cluster-wide by design (`tezcatlipoca-engine/infra/collisions.py:431-445`; `run.log:38`). The gate runs *after* the reuse decisions, so the run wasted no work.
- [engine] Preflight's template-reuse path worked as documented here: "holds this competition's template — kept for reuse (rebuilt only on hash drift)" for 1140/1150/1151/1152 (`run.log:31-34`) — hash-stamped reuse, no rebuild, contrast run-0439dab9 §reclaim.
- [engine] The refused IP came from a config default, not an operator choice: the dashboard passed no `--engine-mgmt-ip` (DB params `engine_mgmt_ip=None`, `run.log:19`), yet `collisions.py:447-455` distinguishes "operator-set" from `TEZ_ENGINE_MGMT_IP_IS_DEFAULT` — a dashboard deploy with `None` lands in neither camp cleanly. Deploy tier should always pass an explicit mgmt IP (every sibling run in this batch did: 10.0.0.253/.254).
- [dashboard] `state=failed rc=1` with `error=null` (`events` seq 3) even though `run.log` ends with one single-line ERROR that names the fix; the operator/queue sees a bare failure. Same pattern in all 6 runs of this batch.
- [dashboard] `stage` never advanced (`""`) and no reclaim was submitted — correct here: `ranges.has_vms()` was false so `_auto_reclaim` no-ops by design (`dashboard/runner.py:967-970`).
- [comp:scrim-one-light] `comp/estate-state.json` in a fresh dashboard workspace carries a foreign `identity.run_id` (run-74e25b91) with `last_phase=0` — the workspace seed is not this run's state; harmless only because teardown matches full tag sets.

## Loose ends
- Whether 10.0.0.252 is this worktree profile's `engine.mgmt_ip` default or an inherited `.env` value — the run dir keeps no copy of the resolved profile, so the provenance of the refused IP cannot be proved from this run alone.
- Whether run-74e25b91's engine (vmid 1420) should still have been live at 19:55 on 11-23, i.e. whether a prior range was overdue for teardown.

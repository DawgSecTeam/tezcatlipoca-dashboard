# run-a237d46e — tdred-2026 / deploy (failed, rc=1, 2026-11-08 23:13)

**One line:** The same `base-ubuntu24.04-fix` template refusal as run-9fe16163, 16 hours earlier and on a different engine rev — the failure is the comp, not the engine.

## Facts
- engine ref `main` @ `c80c57a0cb52`; 1 team (181); scoring vmid 2600; mgmt 10.0.0.250; node `proxmox`, endpoint `https://10.0.0.150:8006`, datastore `hdd`, tpl 955.
- DB: created 23:13:03, started 23:13:04, ended 23:13:07 → **2.6 s**; `state=failed`, `rc=1`, **`stage=''`, `error=null`**.
- Command line (`run.log:19`): same as the later attempt — `--teams 1 --yes --scoring-vmid 2600 --team-identifiers 181 --engine-mgmt-ip 10.0.0.250 --engine-node '' --team-node '' --hold-start`.
- Exit path (`run.log`):
  ```
  22: Reusing existing competition 'tdred-2026'.
  28:   Effective target: endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.250
  12:  ERROR: box template(s) with no tagged template on the cluster: base-ubuntu24.04-fix. Clones would fail mid-apply; available: ... base-ubuntu24.04 ...
  14: [dashboard] failed rc=1
  ```
- Estate: `last_phase=0`, `resources=[]`, mgmt_ip unset, teardown none.
- Sibling attempt: **run-9fe16163** (2026-11-09 15:34, engine `48989a37`), byte-identical refusal.

## What happened
This is the first of two attempts in this batch. The deploy seeded the workspace, resolved the target to `node=proxmox` and ran the box-template preflight, which refused because the comp asks for `base-ubuntu24.04-fix` and the cluster ships only `base-ubuntu24.04`. Nothing was built, so the run died in under 3 s with rc=1 and an empty stage. The identical failure recurred the next afternoon on a newer engine rev, which removes the engine as the variable and points at the comp definitions.

## Findings
- [comp:tdred-2026] `-fix` template suffix not present on this node (`run.log:12`); confirms `known-issues: Box templates are per-node names; the competitions seed is drifted`. This run and run-9fe16163 are the same defect twice, 16 h apart.
- [engine] Preflight refuses correctly and before any mutation (`run.log:12`), including printing all 41 available template names — the check did its job; a 2.6 s refusal is the desired behaviour.
- [dashboard] 2.6 s failure with `stage=''`, `error=null`: the row is indistinguishable from a crash. The dashboard stores no preflight-refusal class, even though the engine's message is a self-contained refusal.
- [dashboard] The run dir is 28 KB (definitions + log) but `has_comp=true` and the estate doc exists with `last_phase=0` — a workspace was created and abandoned for a refusal that could have happened before seeding.
- [engine] `--engine-node '' --team-node ''` silently became `node=proxmox` (`run.log:28`); with a multi-node profile this would be ambiguous, and the dashboard always sends empty strings for both (see every deploy row's `params`).
- [comp:tdred-2026] Its purpose is validating the teardown engine end to end; two consecutive deploy refusals mean no teardown-redesign evidence exists in this batch.

## Loose ends
- The `-fix` drift itself is already tracked in known-issues; the open question (revert vs commit vs per-node template resolution) is not answerable from a refusal log and is out of scope here.

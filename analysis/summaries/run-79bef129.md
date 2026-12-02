# run-79bef129 — cde-2026 / scrim (failed, rc=1, 2026-11-12 23:20)

**One line:** the 120-min cde-2026 scrim died 2.9 s in, at deploy preflight, because the workspace's `boxes.json` asks for `base-fedora44-fix`, a template name that does not exist on this node.

## Facts
- engine `origin/main` @ e9a876f7f239; https://10.0.0.150:8006, proxmox/hdd, tpl 955, engine-mgmt 10.0.0.251; teams 2 (127,128), scoring-vmid 1278, duration-min 120, cycle-timeout 900, `--keep-templates`.
- duration 2.9 s (23:20:28 → 23:20:31); run.log 29 lines; the inner deploy log is `comp/.automated-tests/untagged-20261113-042028/deploy.log` (2 KB, 13 lines).
- `comp/boxes.json` web01 template = `base-fedora44-fix` (ad01/ftp01 `base-windows-server`, db01 `base-ubuntu24.04`).
- exit path (`run.log:54-56`):
```
RuntimeError: deploy failed rc=1; stderr tail: oncloudinit, base-windows-server, challenge-broadneck-post-template, … vyos-provision, workshop-template-windows-ad, … workshop-windows-fundamentals; full log: …/untagged-20261113-042028/deploy.log; fix and resume with --skip-deploy/--from-phase
[dashboard] failed rc=1
```

## What happened
`run-agent-scrim.py` staged its deploy, which refused the range before cloning anything: the only decisive sentence is in the inner deploy.log — "ERROR: box template(s) with no tagged template on the cluster: base-fedora44-fix. Clones would fail mid-apply" — followed by a ~700-character inventory of the 47 templates the node does have (including `base-fedora44`). The scrim harness surfaced that inventory as the "stderr tail", so run.log never shows the missing name. The run failed at the staging deploy step; no range, no cycles, no evidence set beyond the empty `untagged-20261113-042028`.

## Findings
- [comp:cde-2026] The workspace pins `base-fedora44-fix`, which does not exist on hdd-150 (the node has `base-fedora44`). This is `known-issues: Box templates are per-node names; the competitions seed is drifted` — confirmed, not new. Evidence: `comp/boxes.json` step 4; `deploy.log:13`.
- [engine] The error propagated to run.log is tail-truncated to the last ~1 KB, which for this message is exactly the available-template dump; the decisive "base-fedora44-fix" sentence is dropped. The operator's first surface shows a template catalogue instead of the cause. Evidence: `run.log:54` vs `deploy.log:13`.
- [comp:cde-2026] The drift is per-workspace, not per-competition: this run's `boxes.json` says `-fix`, while run-4f8dce5f's (same comp, same engine rev, 2 minutes later) says `base-fedora44` and its clone succeeded (`deploy.log:1263`). Two cde-2026 run dirs disagree about the same box's template. Evidence: `run-79bef129/comp/boxes.json` vs `run-4f8dce5f/comp/boxes.json`; `run-4f8dce5f/comp/.automated-tests/untagged-20261113-042206/deploy.log:1263`.
- [engine] Refusing before cloning is the right behaviour ("Clones would fail mid-apply"), and it cost nothing: no VM created, estate untouched. Evidence: `deploy.log:13`; `comp/estate-state.json` (resources=0, last_phase=0).
- [dashboard] Nothing of the cause reaches the board: state=failed, rc=1, `stage` empty, `error` NULL, and the run dir has no evidence set to open. Evidence: dashboard.sqlite3 row run-79bef129.
- [dashboard] The run is one of two same-range attempts 2 minutes apart (with run-4f8dce5f) that failed for unrelated reasons and are not linked. Evidence: DB rows; cross-ref `run-4f8dce5f`.

## Loose ends
- Both same-rev runs say "the comp dir arrived without compile-packet's gitignored outputs", so the `-fix` name could come from the committed boxes seed or from the packet compile — I could not tell which step introduced it.
- The scrim flags (`--skip-deploy/--from-phase`) are suggested for a deploy failure that a scrim cannot skip; not tested here.
- run-4f8dce5f (23:22, 2 min later) then deployed the same comp on the same node with the un-suffixed template and failed later, in phase 4.
- Cross-ref: run-6c69008a (11-24) refused this comp later on a VM/bridge collision rather than a template gap.

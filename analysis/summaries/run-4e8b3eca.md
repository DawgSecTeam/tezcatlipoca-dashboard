# run-4e8b3eca — scrim-one-light / deploy (succeeded, rc=0, 2026-11-18 01:26)

**One line:** a second two-team scrim-one-light deploy that rebuilt nothing — it adopted the previous run's engine template and goldens on the node's hash stamp and retagged them to this run.

## Facts
- engine `origin/prep-snapshot` @ dcd5c9abdba1; https://10.0.0.150:8006, proxmox/hdd, tpl 955, engine-mgmt 10.0.0.254; teams 2 (152,153), scoring-vmid 3300, pinned `red01_ip 10.0.0.245`.
- duration 63.0 min (01:26:18 → 02:29:19); only 21 KB of log (vs 193 KB for the full build of the same comp in run-4b30bf22); slowest ops `[8] snapshot` 9.1 s, `[4] prep_apt` 8.3 s, `[predomain] nakon` 6.4 s; 6 team boxes + engine; 4 injects created at start.
- Preflight: engine template 3440 and goldens 3450 (win02) / 3451 (web01) / 3452 (db01) "kept for reuse (rebuilt only on hash drift)"; dst free 1198 GB vs ~410 GB needed; `remote_access 0` → "Remote access: skipped".
- exit path (run.log tail):
```
  scrim-one-light is live
  START HELD:    the competition is NOT started — begin it with
[dashboard] succeeded rc=0
```

## What happened
Phase 1 reclaimed interrupted clones, phase 2 reused the engine template with the note "no local hash record in this worktree", phase 4 skipped the golden build entirely ("Golden set already converted (3 template(s))"), retagging 3440 and 3450-3452 to run-c5625d98. Team boxes were cloned as linked clones of those goldens, prep completed and the range was held at start. This run dir then became the shared workspace for the twelve `run-c5625d98*` scrim evidence sets and was finally destroyed on 2026-11-23T16:00 by run-f44496fd ("destroyed 14").

## Findings
- [engine] Template reuse is decided without a local hash record, and the log admits it: preflight says "rebuilt only on hash drift", phase 2 says "Engine template reuses on the node's hash stamp (no local hash record in this worktree)", phase 4 says "skipping build (resume; M4 hash gate passed or rebuild already handled upstream)". That disjunction means the hash gate may not have been evaluated at all, so a changed Compfile/box set can silently reuse a stale golden. Evidence: `run.log:14-17`, `run.log:41`, `run.log:114`.
- [engine] Adoption rewrites ownership: `vmid 3450-3452: ownership tags updated to ['comp-scrim-one-light','run-c5625d98','tezcatlipoca','tezcatlipoca-golden']` — the goldens built by the previous run no longer carry that run's tag, and destroy is tag-strict (`run-82d23a2d/run.log:56`), so the previous owner could no longer reclaim them. Evidence: `run.log:115-117`.
- [dashboard] The run dir's estate now reports another run's teardown: `teardown.run_id=run-c5625d98`, `destroyed 14`, `updated_at=2026-11-23T16:04`, five days after this run ended (DB ended_at 2026-11-18T02:29:19). The run page therefore shows a dead range, not this deploy's held one. Evidence: `comp/estate-state.json §teardown`; dashboard.sqlite3.
- [dashboard] Its 21 KB log and missing rebuild lines make this deploy look degraded next to run-4b30bf22 until you read the template-adoption notes — the board's "duration 63 min, succeeded" gives no hint that no golden was rebuilt. Evidence: log sizes `wc -c`; `run.log:113-117`.
- [engine] `red01 IP 10.0.0.245` and engine mgmt `.254` are pinned in the Compfile with the comment "three ranges deploy concurrently here" — the run relies on pinned placements rather than discovery, and preflight can only mark them "UNVERIFIED" (5 guest(s) with no agent). Evidence: `run.log:21-22`.

## Loose ends
- Whether the adopted goldens (built 11-16 by run-08401dde) still matched this workspace's box set cannot be proven: the log's "M4 hash gate passed or rebuild already handled upstream" is a non-assertion.
- The 12 scrims this workspace later hosted are outside this batch; only their verdicts were visible here.
- The estate `templates.updated` stamp (2026-11-18 0x) and the node-side hash stamp cannot be compared from the run dir because no local hash record was written.
- Cross-ref: run-4b30bf22 (11-16) built the same comp's goldens 3450-3452; this run adopted them two days later.

# run-4b30bf22 — scrim-one-light / deploy (succeeded, rc=0, 2026-11-16 16:21)

**One line:** full two-team scrim-one-light range deployed clean to phase 8 and left HELD START; the only anomaly is that the run dir carries 1.8 GB of frozen C2 payload binaries.

## Facts
- engine `origin/prep-snapshot` @ efefb47afe88; https://10.0.0.150:8006, proxmox/hdd, tpl 955, engine-mgmt 10.0.0.254; teams 2 (152,153), scoring-vmid 3300.
- duration 83.4 min (16:21:18 → 17:44:44); slowest ops: `[6] fix_services` 16.5 s, `[2] wait_engine_ssh` 16.2 s, `[4] prep_apt` 13.8 s; 6 team boxes (win02/web01/db01 per team) + engine + goldens; 4 injects loaded.
- Compfile: `assume_breach 1`, `assume_breach_depth 2`, `red.engine tlaloc`, "per-team concurrent-down cap off", `remote_access 0`, pinned `red01_ip 10.0.0.245`.
- exit path (run.log tail):
```
  scrim-one-light is live
  START HELD:    the competition is NOT started — begin it with
Saved to: competitions/scrim-one-light/  (credentials.txt, mode 0600)
[dashboard] succeeded rc=0
```

## What happened
A clean rebuild (engine template 3440 and goldens 3450-3452 built in this worktree, unlike the later run that adopted them), both team subnets 192.168.152/153 cloned as linked clones, DNS/auth/apt prep, services hardened, 4 injects loaded, engine at 10.0.0.254 held at start. The dashboard recorded succeeded rc=0 at phase 8/8. The range was then used for the whole `run-08401dde*` scrim series later the same day and torn down on 2026-11-17T16:46 by destroy run-16e94d73 ("destroyed 10"), which overwrote this run's estate document.

## Findings
- [dashboard/retention] 1949.9 MB of the run dir is `comp/red/intel/red/payloads` = 1.8 GB: 45 frozen C2 payloads (16 Windows `.exe` ≈ 48–49 MB each, 28 `.bin` + manifest). The live `comp/red/payloads` holds only `manifest.json` (20 K), i.e. the binaries exist only inside the nested intel snapshot. Evidence: `du -sh runs/run-4b30bf22/comp/red/intel` = 1.8G; `ls comp/red/intel/red/payloads`; `comp/red/payloads/manifest.json`.
- [engine] The written-red posture for this comp plants a full 60-payload matrix per box/transport set (`win02-152-http.exe`, `db01-152-mtls.bin`, …) into the workspace, not into a shared cache — every re-deploy of this comp duplicates ~1.8 GB. Evidence: same dir listing; `comp/Compfile §assume_breach 1`.
- [dashboard] The run's estate view is no longer its own: `teardown.updated_at=2026-11-17T16:46:43`, `teardown.run_id=run-08401dde`, `estate destroyed 10`, one day after the deploy ended (DB ended_at 17:44:44 on 11-16). A reviewer reading the run dir sees the next day's teardown, not this deploy's live range. Evidence: `comp/estate-state.json §teardown`, dashboard.sqlite3 row.
- [harness] Workspace context: the range deployed here produced the `run-08401dde-run5/-run7/-run8` verdicts — all NOT READY (restore_reactions 0–2 vs ≥3, blue injects 0, notebook 0–8), the short-window pattern already tracked in the ledger. Not a defect of this deploy. Evidence: `comp/.automated-tests/index.json` + those `INTERACTION.md` §Gates.

## Loose ends
- Whether the 1.8 GB intel copy is a deliberate frozen-matrix artifact or an accidental recursive copy of the workspace into `red/intel/` (it mirrors `boxes.json`, `Compfile`, `teams.json` too) — needs the red-capture code to confirm.
- The comp ships 4 injects; no scrim on this workspace ever recorded an inject submission, but that is the later runs' evidence, not this deploy's.
- The workspace later hosted the `run-08401dde*` series (start → 8 scrims → destroy, 2026-11-16 17:47…11-17 16:43); this deploy's own held range is therefore only reconstructable from the log, not from the estate doc.
- Cross-ref: run-4e8b3eca (11-18) reused these exact templates (engine 3440, goldens 3450-3452) and retagged them to its own run.

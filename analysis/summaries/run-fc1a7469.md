# run-fc1a7469 — splunk-scenario / deploy (failed, rc=1, 2026-11-08 23:14)

**One line:** An 11-second deploy that died at the same `vendor/nakon` missing-submodule check as run-d9c3e769 four days later — the run never got past preflight.

## Facts
- engine `main` @ `c80c57a0cb52` (the same rev as run-e1bf09a0, two minutes earlier); node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (181); `scoring_vmid=2600`; mgmt 10.0.0.250; `--hold-start`.
- DB: created 23:14:24 → ended 23:14:36 = **11 s**; rc=1; stage empty; estate 0 resources, `last_phase=0`.
- Preflight that passed (`run.log:11-17`): 2 templates with cloud-init, all 3 box templates, engine vmid 2600 / template 2740 / goldens 2750+ free, 1311 GB free vs ~370 GB, vmbr0 present; engine address 10.0.0.250 waived as `UNVERIFIED (4 running guest(s) have no agent …)`.
- Exit path (`run.log:33-71,73`): traceback through `infra/gates.py:286 catalog_gate` → `subprocess.run([sys.executable, "-m", "nakon", "catalog", "check", …], cwd=str(NAKON_DIR))` → `FileNotFoundError: [Errno 2] No such file or directory: 'vendor/nakon'` → `[dashboard] failed rc=1`.
- `common/constants.py:168` defines `NAKON_DIR = Path("vendor/nakon")` (relative); the process cwd is the per-run worktree.
- Pairing: run-e1bf09a0, same rev, two minutes earlier, failed on the missing headscale block — two smoke deploys of new comps in one minute (`dashboard.sqlite3 runs`, 23:12 and 23:14).
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-08/run-fc1a7469/`; paths below are run-relative.

## What happened
The deploy reused `splunk-scenario`, passed the capacity/template checks, then invoked the nakon catalog check with `cwd=vendor/nakon`. That directory does not exist in the run's engine worktree, so `subprocess.run` raised before nakon was ever started. The run ended 11 s after creation with a raw `FileNotFoundError` naming a relative path.

## Findings
- [engine] Same relative-`NAKON_DIR` defect as run-d9c3e769 (`common/constants.py:168`): the catalog gate hard-codes `Path("vendor/nakon")` and fails with `FileNotFoundError` when the worktree's submodule is empty (`run.log:71`).
- [dashboard] `dashboard/runner.py:1047-1059` seeds `vendor/nakon` by symlink or `git submodule update --init` with `capture_output=True` and no rc check, so a missing submodule is only discovered by the child process seconds later; both runs that hit this class are dashboard-launched deploys.
- [engine] No engine-start self-check for required bundles: `python -m nakon` is assumed present until a deploy needs it, so a broken engine checkout fails per range instead of at startup.
- [engine] The preflight waived the engine management address as `UNVERIFIED` because four guests lack an agent — one is vmid 99999999 `testimage` — so the address was never actually confirmed free (`run.log:16`).
- [dashboard] Two deploys of brand-new comps were launched in the same minute on the same cluster; neither had a preflight for the engine environment (nakon/headscale), so both failed for setup reasons unrelated to the competitions.

## Loose ends
- Whether the worktree's submodule init was attempted at all for this run: the check-in code discards the submodule command's output, so its error is unrecoverable.
- Whether splunk-scenario's own catalog is valid; the deploy never reached it, and the later successful builds (run-7ca90c31, 11-24) are outside this batch.

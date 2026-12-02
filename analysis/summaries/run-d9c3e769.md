# run-d9c3e769 — sliver-practice-4box / scrim (failed, rc=1, 2026-11-12 00:19)

**One line:** A 21-second non-event: preflight passed, then the catalog gate could not find the `vendor/nakon` submodule checkout, and the next attempts on this range failed within minutes too.

## Facts
- engine `main` @ `242bb9b3dd90`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (165); `scoring_vmid=2700`; mgmt 10.0.0.253; `--duration-min 45 --cycle-timeout 1500`.
- DB: created 00:19:39 → ended 00:20:01 = **21 s**; rc=1; stage empty; estate 0 resources, `last_phase=0`.
- Preflight reached (`run.log:10-16`): 3 templates with cloud-init, all 4 box templates, engine/template/goldens free, 1315 GB free, vmbr0 present; IPs 10.0.0.253 and 10.0.0.199 waived as `UNVERIFIED (4 running guest(s) have no agent)`.
- Exit path (`run.log:25-53`): `RuntimeError: deploy failed rc=1; stderr tail: ...` → `subprocess.run([sys.executable, "-m", "nakon", "catalog", "check", ...], cwd=str(NAKON_DIR))` → `FileNotFoundError: [Errno 2] No such file or directory: 'vendor/nakon'` → `[dashboard] failed rc=1`.
- The cwd is the per-run worktree `.../runs/run-d9c3e769/engine`; `common/constants.py:168` defines `NAKON_DIR = Path("vendor/nakon")`, a relative path.
- Three sibling attempts in the same 6 minutes: run-1112e239 (00:16), run-40ff4644 (00:18), run-d9c3e769 (00:19), run-bd3e4485 (00:22, cancelled). Later retries that morning (run-102f5c51 01:05, run-7f9b1c50 10:19) also failed.
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-12/run-d9c3e769/`; paths below are run-relative.

## What happened
The scrim's deploy printed its effective target and ran the whole preflight, then invoked `python -m nakon catalog check` with `cwd=vendor/nakon`. In this run's engine worktree that directory does not exist, so `Popen` raised before nakon started. The wrapper turned the deploy's rc=1 into a `RuntimeError` quoting only a truncated stderr tail, and the run ended 21 s after it began. Nothing was created on the node.

## Findings
- [engine] `NAKON_DIR = Path("vendor/nakon")` (`common/constants.py:168`) is relative to the process cwd, so the catalog gate silently assumes the engine checkout's vendor tree is populated; when it is not, the failure is a bare `FileNotFoundError: 'vendor/nakon'` with no hint that nakon is missing (`run.log:53`).
- [dashboard] The per-run worktree seeds `vendor/nakon` either by symlink to the configured nakon checkout or by `git submodule update --init vendor/nakon` with `capture_output=True` and **no return-code check** (`dashboard/runner.py:1047-1059`); a failed init is invisible and resurfaces 21 s later as the engine error above.
- [engine] This is the same failure as run-fc1a7469 four days earlier on another competition (same class of run, same rev family); the gate has no "nakon bundle tool present" assertion, so it re-fails at deploy time rather than at engine start.
- [harness] The retry pattern is unthrottled: four scrim attempts on this one competition within six minutes (run-1112e239 00:16, run-40ff4644 00:18, this 00:19, run-bd3e4485 00:22 cancelled), each starting a fresh deploy; this one dies at the catalog gate in 21 s (`dashboard.sqlite3 runs` rows).
- [engine] The preflight again waived both management addresses as `UNVERIFIED` because four guests had no agent — one of them vmid 99999999 (`testimage`), a junk record the API still lists (`run.log:15`).

## Loose ends
- Whether the submodule URL (`git@github.com:DawgSecTeam/nakon.git`) needed an SSH key the dashboard service does not have; the failure leaves no record because the init output is captured and discarded.
- The `untagged-20261112-051940` evidence set has `kind=scrim` but no phases and no verdict — it is a stub from the aborted attempt, not a scored run.

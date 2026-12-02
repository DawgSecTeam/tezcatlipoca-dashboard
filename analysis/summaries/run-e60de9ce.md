# run-e60de9ce — sliver-practice-4box / scrim (failed, rc=1, 2026-11-15 17:21)

**One line:** The 45-minute scrim's staged deploy died after 33 min in phase 7 when one QEMU guest-agent call on red01 (vmid 2680) timed out; the workspace was later resumed and produced a GREEN scrim under a different run.

## Facts
- engine `main` @ `cb8f97d41278`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (165); `scoring_vmid=2700`; mgmt 10.0.0.253; `--duration-min 45 --cycle-timeout 1500 --keep-templates --red-tunnel off --enable-red-llm`.
- DB: created 17:21:42 → ended 17:54:40 = **1977 s**; rc=1; stage `deploy`.
- Sequence (`run.log:12-19`): dc01/win01 team boxes planted via nakon, credlist SQL users ensured on 192.168.165.6, then `red01 : cloning vmid 2680 from template base-ubuntu24.04 (vmid 955)` and `[!] Deploy failed during phase 7 of 'sliver-practice-4box'`.
- Exit path (`run.log:48-50`): `requests.exceptions.HTTPError: 500 Server Error: VM 2680 qga command 'guest-exec-status' failed - got timeout for url: https://10.0.0.150:8006/api2/json/nodes/proxmox/qemu/2680/agent/exec-status?pid=878` … `[dashboard] failed rc=1`.
- The GREEN verdict in this dir is **not this run's**: set `run-4c4a9507-run2`, `test.json.created_by` = run-f5d82929 (worktree `.../run-f5d82929/engine`, rev 7808b05), created 2026-11-16 20:46:22, verdict GREEN score 14, 10+/0-/1 n/a (takedowns 11, restore_reactions 7, tactics 5, footholds 2, max_down 4; blue cycles 3, restorations 5, notebook 17).
- That set exists because the same workspace was reused: run-ebbc1f3d `resume_deploy` succeeded 11-16 19:57, then run-14863ffc (scrim, failed) and run-f5d82929 (scrim, succeeded) with `params.comp_dir .../run-e60de9ce/comp`.
- `comp/estate-state.json` now reads `last_phase=8`, `seeded=true`, 5 resources (engine_template 2840, goldens 2850-2853) and was last written **2026-11-16 21:40** — 27 h after this run ended.
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-15/run-e60de9ce/`; paths below are run-relative.

## What happened
The scrim ran a full deploy first. It got as far as phase 7, planted the two Windows boxes and prepared db01, then cloned red01 and called its guest agent. The agent call timed out, the Proxmox API returned 500, and the deploy aborted; the wrapper surfaced it as a `RuntimeError` with a truncated stderr tail. The range was left with the engine template and four goldens. The next evening a `resume_deploy` on the same workspace finished the range, a first scrim at 20:39 failed, and a second (`-run2`) at 20:46 scored GREEN 14 — the record the digest now shows for this run.

## Findings
- [engine] One `guest-exec-status` timeout kills the deploy at phase 7: the call goes through the retry wrapper (`infra/client.py:110`, attempts=4) and still ends in HTTP 500 (`run.log:48`), and nothing on the red01 clone path treats an unanswered agent as retryable.
- [engine] The failed phase leaves the engine template and four goldens (`estate-state.json` resources) with `teardown_steps: 0`; nothing reclaims them, and the retry had to adopt them.
- [dashboard] The run's workspace record is mutable after the fact: the estate on disk says `last_phase=8` and `seeded=true`, written 2026-11-16 21:40 by later runs on the same `comp_dir`; this run's actual stop (phase 7) survives only in `run.log:19`.
- [harness] A GREEN verdict is filed under a failed run's directory: `run-4c4a9507-run2/INTERACTION.md` (generated 11-16 21:36) names worktree `run-f5d82929`, so per-run readers get a passing scrim for a run that never reached T0.
- [tlaloc] red01 is cloned from the plain `base-ubuntu24.04` (vmid 955) and probed over QGA immediately in the same phase, with no readiness check between the clone and the first exec in the log (`run.log:17`).
- [harness] The scrim wrapper's error text is a 2 KB stderr tail ("us", "params={...}") that omits the exception class; the decisive 500 is only on the final line (`run.log:32-48`).

## Loose ends
- Why the guest agent timed out (agent not installed in the base template vs VM still booting) — the per-VM qga log is not in the run dir.
- Whether run-14863ffc's failure (20:39) was the failed half of the same `-run2` sequence; its dir is separate and was not read here.

# run-7f9b1c50 — sliver-practice-4box / scrim (failed, rc=1, 2026-11-12 10:19)

**One line:** The scrim's staging deploy got through phases 1-6 and died in phase 7 when tlaloc's Sliver payload matrix refused a `windows/amd64` build on red01, killing the scrim before any interaction.

## Facts
- engine ref `main` @ `08fce92a7850`; comp `sliver-practice-4box` (4-box team: Windows DC+member, Linux web+db, `red.c2_engine sliver`, `red.c2_implant_spread full`); 1 team (165); mgmt 10.0.0.253; scoring vmid 2700; `--keep-templates --red-tunnel off`; duration target 45 min.
- DB: created 10:19:15, started 10:19:17, ended 10:33:24 → **847 s**; `state=failed`, `rc=1`, **`stage='deploy'`, `error=null`**.
- Scrim harness set `untagged-20261112-151915` (created 10:19:18, `phase=deploy`, no verdict); nested deploy set `run-7689bcd6` (created 10:40:44, `phase=None`, no verdict).
- Deploy log `comp/.automated-tests/untagged-20261112-151915/deploy.log` settled phases: p2 engine_template 2840 (10:19:38), p4 goldens 2850-2853 (`at` 10:21:50), p6 pre-domain pass ok, then:
  ```
  148: c2 engine   : sliver (red.c2 / red.c2_engine in .../comp/Compfile)
  149: sliver      : ok on 10.0.0.199 — reached install, operator, transport ports 8888, 8080, 8443, 53, 51820, build servers 1
  152: [!] Deploy failed during phase 7 of 'sliver-practice-4box'.
  153:     Resume with: ... --from-phase 7 --yes
  ```
- Exit path (`run.log`):
  ```
  32:RuntimeError: deploy failed rc=1; stderr tail: ob in jobs]
  50: details = "invalid compiler target: windows/amd64"
  51: debug_error_string = "...Error received from peer ipv4:10.0.0.199:31337 ... 2026-11-12T15:33:23.397475659+00:00, grpc_status:13 ..."
  54:[dashboard] failed rc=1
  ```
- Cause chain: `red/tlaloc_ops.py:705 plant_assume_breach` → `Sliver c2-prep (payload matrix) failed on red01` → tlaloc `cli.py:334 _build` → `c2/sliver.py:310 build_payload` → `:91 _call("Generate")`.
- Estate after run: teardown recorded 10:41:39, `[estate] ok — destroyed 7`, `red01 vmid 2680` destroyed, but `resources` still lists engine_template 2840 + goldens 2850-2853 (kept: `--keep-templates`).
- Same range attempted earlier as **run-bd3e4485** (cancelled).

## What happened
The scrim staged a fresh deploy in `comp/`, which built the engine template and the four goldens and ran the pre-domain sweep. In phase 7 `plant_assume_breach(start_loop=False)` provisioned red01 (vmid 2680, 10.0.0.199), brought Sliver up on it — the log explicitly says the server, operator and all transport ports plus 1 build server were reachable — and then asked it to `Generate` the implant matrix. The server answered the unary call with `StatusCode.INTERNAL: invalid compiler target: windows/amd64`, the payload builder raised, and `plant_assume_breach` wrapped it into a deploy-fatal RuntimeError. The scrim's `stage_deploy` turned that into `RuntimeError: deploy failed rc=1`, so the run ended before the interaction phases. The driver left the engine template and goldens in place (`--keep-templates`), and a teardown at 10:41 destroyed the 7 disposable resources (engine, boxes, bridges), leaving the 5 templates/goldens recorded as live.

## Findings
- [tlaloc] The Sliver C2 `Generate` call hard-fails the payload matrix on the `windows/amd64` target: `grpc_status:13`, `details="invalid compiler target: windows/amd64"`, peer `10.0.0.199:31337` (`run.log:50-51`). With `red.c2_implant_spread full` on a range whose team1 has two Windows boxes, this makes the Windows half un-seedable; the target string or the server's build capability (only 1 build server reported, deploy.log:149) must be reconciled.
- [tlaloc] A single failed payload aborts the entire assume-breach planting instead of degrading to the transports/targets that do build (`red/tlaloc_ops.py:705` raises out of `plant_assume_breach`), which is what turns a red-agent problem into a failed range deploy.
- [engine] Red-agent seeding is inside deploy phase 7, so a red failure is indistinguishable from an infrastructure failure: the operator gets "Deploy failed during phase 7" plus a tlaloc stack, not "red agent failed to arm".
- [engine] The staging error's quoted `stderr tail` is byte-truncated mid-word — `stderr tail: ob in jobs]` (`run.log:32`) — and the inner tail starts mid-statement (`RuntimeError: ...: t` then `raise self._exception`, deploy.log:240). The one line an operator reads first is unusable; the full-log path in the same message is the only reason the cause is recoverable.
- [engine] The run dir keeps a full `engine/` worktree (tracebacks point at `runs/run-7f9b1c50/engine/...`), i.e. the crashed-run worktree was not released.
- [comp:sliver-practice-4box] The comp asks for `red.c2_implant_spread full` with Windows members in the lineup but ships no note that its Sliver server cannot build Windows payloads (`comp/Compfile` head); the same shape would fail every retry.
- [dashboard] `state=failed, rc=1, stage='deploy', error=null` — the dashboard cannot say "red payload build failed" and there is no verdict/evidence set for the scrim the operator asked for (both sets have `verdict=None`).

## Loose ends
- Whether the `windows/amd64` refusal is a Sliver version limit (no mingw/Go cross toolchain on red01) or tlaloc sending the wrong target spelling cannot be decided from this log alone. That is the first thing to reproduce.
- The 5 template/golden VMs (2840, 2850-2853) were intentionally kept (`--keep-templates`); no later run in this batch reuses them, so whether they were ever cleaned is unknown.

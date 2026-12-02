# run-14863ffc — sliver-practice-4box / scrim (failed, rc=1, 2026-11-16 20:39:11 local)

**One line:** `--skip-deploy` scrim attempt that passed verify and its pre-T0 fire test, then died 139 s in on a **missing LLM API key** in the blue-model preflight — no agent cycles ran, no evidence tree exists.

## Facts
- Driver + rev: `run-agent-scrim.py --competition sliver-practice-4box --comp-dir …/runs/run-e60de9ce/comp --teams 1 --duration-min 45 --red-model qwen3.8-27b --blue-model qwen3.8-27b --llm-base-url http://10.0.0.212:4000/v1 --blue-base-url … --skip-deploy --cycle-timeout 1500 --scoring-vmid 2700 --team-identifiers 165 --engine-mgmt-ip 10.0.0.253 --keep-templates --red-tunnel off --enable-red-llm` (`run.log:2`). Engine `origin/main @ cb8f97d41278`.
- DB: stage `verify`, 20:39:13 → 20:41:32 (139 s), rc=1, `error` NULL. Scrim key: `…/run-e60de9ce/comp/.automated-tests/run-4c4a9507` (`run.log:3-4`).
- Concurrency warning: `another tezcatlipoca range is RUNNING on proxmox (run-08401dde: 8 guest(s), run-84c0e45d: 10 guest(s), run-e0309a7d: 3 guest(s)) … (one run lost red01 exactly that way)` (`run.log:7`).
- Verify interim: 10 pinned checks, plant coverage 4/4, `RESULT: PASS` (`run.log:23-39`). Fire test: `down_detected=True restored=True healed=True`, web01 http 000→200 (`run.log:41-51`).
- Exit path (`run.log:52-68`):
  ```
    File "…/run-14863ffc/engine/scrim/blue_agent.py", line 73, in assert_model_served
      key = endpoints.api_key(base_url)
    …
  RuntimeError: no API key: set OPENROUTER_API_KEY (or the provider's key env)
  [dashboard] failed rc=1
  ```

## What happened
The harness generated the packet, stopped the red director for the fire test, ran an interim verify (PASS), proved the kill/restore loop end to end (`down_detected/restored/healed` all True, restore attempt 1), and only **then** called `blue_agent.preflight_blue_models` (`scrim/cli.py:211` per the traceback). `endpoints.api_key` found no key for the LiteLLM endpoint and raised. The process died with no cleanup shown: the red director was stopped at 20:39:14 (`run.log:12`) and nothing in the log restarts it.

## Findings
- [engine] **Sequencing defect:** the LLM reachability/credential preflight runs after the range has been disturbed (packet regeneration, red director stop, a real service kill + restore). A `--skip-deploy` scrim with no key should refuse in the first second; here it cost 139 s of live-range disruption. Evidence: `run.log:41-51` (fire test) precede the traceback at `run.log:52`; confirmed in current code, `scrim/cli.py` calls `red_link.stop_red_director` → `fire_test.stage_verify` and only then `blue_agent.preflight_blue_models` (`scrim/cli.py:216`).
- [engine] No exception-path cleanup visible: "red director stopped for the pre-T0 fire test (restarted after the seed)" (`run.log:12`) but the seed never ran, so the range was left with red's director stopped (`run.log:12` vs no restart line through `:68`).
- [engine] Error text names `OPENROUTER_API_KEY` for a self-hosted `http://10.0.0.212:4000/v1` endpoint (`run.log:65-66`) — misleading hint; `scrim/endpoints.py:42-43` raises one generic message for every base URL.
- [dashboard] The submit params carry `llm_base_url`/`blue_base_url` but no key/env field (`runs.params` row) — the queue cannot preflight credentials, and DB `error` stayed NULL with stage stuck at `verify`.
- [engine] Warning-only concurrency: 3 other ranges live on the same node, warned but not refused (`run.log:7`) — matches AGENTS "Nothing warns when another deploy is live" reality: it warns, and proceeds.
- [comp:sliver-practice-4box] Range itself was healthy (`RESULT: PASS`, 10 pins, 4/4 plant coverage, `run.log:23-39`); the failure is harness-side, not comp-side.

## Loose ends
Whether `run-4c4a9507`'s folder under `run-e60de9ce/comp/.automated-tests/` holds any phases at all (not read; outside this batch). Whether the red director was ever restarted for that range afterwards.

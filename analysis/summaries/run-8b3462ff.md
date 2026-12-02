# run-8b3462ff — cde-2026 / scrim (failed, rc=1, 2026-11-16 22:54)

**One line:** Pre-T0 verify refused the CDE event on `injects FAIL` alone — every other gate passed — with the standard "not an event to start" message.

## Facts
- engine `main @ 027a420`; run.log 20 KB.
- Verify: `red_teams PASS red01 reached all 2 teams`, `round_loop PASS loop advancing`, `injects FAIL`, `misconfig SKIP`, others PASS/SKIP.
- Exit: `scrim/cli.py:217 stage_red` → `red_stage.py:293/91` → `RuntimeError: pre-T0 verify refused the event: gating FAILs: injects FAIL (verify rc=1). Fix the range, or name acceptable failures with --allow-gate-fail telemetry,injects` → rc=1.

## What happened
The event was refused for its paperwork layer: the injects check failed while red, the loop and the plants were all healthy. The error explicitly names `injects` as an *acceptable* failure via `--allow-gate-fail telemetry,injects`.

## Findings
- [engine] The gate system already has the concept of acceptable failures (`--allow-gate-fail telemetry,injects`) and the error message advertises it — but **no run in the estate uses it**, so the escape hatch is theoretical. This is the clean way to run a rehearsal whose paperwork is not ready.
- [harness] `injects FAIL` is not explained: no count, no HTTP status, no missing inject names — the least diagnosable of the verify checks (contrast `pins_registered` which lists missing pins).
- [engine] Same refusal shape as run-883cc198 (misconfig) and run-46f88c2d (services): three different checks, one message family, all precise about the gate and the remedy.

## Loose ends
Whether `injects` failed because the admin session had none yet (clock not started) or because creation errored — the clock state is not in the quoted section.

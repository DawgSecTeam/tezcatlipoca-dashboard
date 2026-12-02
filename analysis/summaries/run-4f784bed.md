# run-4f784bed — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 09:11)

**One line:** A resume failed with `deploy-all-iocs ended failed — catalog not fully planted`, one of eight identical cde-2026 IOC-planting failures in the estate.

## Facts
- engine `main @ 60826a7`; run.log 5 KB.
- Exit chain: `phases/final.py:103` → ioc deploy → `RuntimeError: deploy-all-iocs ended failed — catalog not fully planted`.
- No stdout/stderr excerpt accompanies the failure (unlike c3rberus bootstrap, which tails 1200 bytes).

## What happened
Phase 7's IOC deployment reported `failed` and the pipeline raised. The log records the status word only; nothing says which IOC, which box, or why.

## Findings
- [engine] **The largest failure cluster in the estate is the least diagnosable**: `deploy-all-iocs`/`build-all-iocs` (8 + 3 runs) prints a status verb and nothing else. The sibling `c3rberus bootstrap` failure at least tails the subprocess output (run-40433265).
- [engine] `catalog not fully planted` is the same condition the scrim's pre-T0 verify later reports as "N of 8 catalog-carrying boxes" (batch A7); the two surfaces describe one number in two vocabularies.
- [engine] Every instance is a resume against `run-4f8dce5f/comp`, so this is one range failing to complete phase 7 across repeated attempts rather than eight independent defects.

## Loose ends
The count (how many of 8 boxes planted) is stated by the scrim path but not here.

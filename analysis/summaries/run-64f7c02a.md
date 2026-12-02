# run-64f7c02a — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 10:40)

**One line:** `deploy-all-iocs ended timeout — catalog not fully planted`: the IOC deploy hung rather than failed, and the log records only the status word.

## Facts
- engine `main @ af0e9cb`; run.log 5 KB.
- Exit: `phases/final.py:103` → `RuntimeError: deploy-all-iocs ended timeout — catalog not fully planted` → rc=1.
- No elapsed time, no per-box output, no timeout value in the message.

## What happened
The IOC deployment hit its internal timeout (or the phase's) and the pipeline raised. This is the `timeout` variant of the 8-run cluster (run-4f784bed is the `failed` variant).

## Findings
- [engine] **No timeout value or elapsed time is printed** — the operator cannot tell whether the timeout is 60 s or 20 min, so tuning it is guesswork. Same for the `failed` variant.
- [engine] The cluster spans 2026-11-13 09:11 → 10:40 on the same range (`run-4f8dce5f/comp`): a retry loop of resume attempts against one failing stage, each costing a full phase-7 entry.
- [engine] `catalog not fully planted` again conflates "some boxes" with "none"; the count is what the next attempt needs.

## Loose ends
Whether the timeout is configured per phase or per IOC batch is not visible in the run.

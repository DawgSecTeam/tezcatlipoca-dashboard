# run-4de523e2 — cde-2026 / resume_deploy (failed, rc=2, 2026-11-13 20:22)

**One line:** The dashboard asked create-competition.py for `--keep-templates`, a flag that driver does not have; argparse rejected the whole command in under a second.

## Facts
- engine `main @ 200b3d9`; run.log 1 KB.
- Command: `create-competition.py --comp-dir …/run-4f8dce5f/comp --competition cde-2026 --from-phase 1 --yes --teams 2 --keep-templates`.
- Exit: `create-competition.py: error: unrecognized arguments: --keep-templates` → `[dashboard] failed rc=2`.

## What happened
A resume was submitted with template retention requested; the dashboard forwarded it as `--keep-templates` to the deploy driver, which has the flag on `destroy-competition.py` but not here (its own usage dump lists `--replant-goldens`, `--hold-start`, `--plan-only`, no `--keep-templates`).

## Findings
- [dashboard] The runner builds driver argv from run params without validating against the driver's option set; a single unknown flag costs the whole run (rc=2 is argparse's exit code, not a driver failure). The same class as `--teams 2` on a 1-team comp (run-33d0ae39).
- [engine] `create-competition.py` help and `--from-phase` semantics are the closest thing to an interface contract; a params→argv validator generated from it would catch this before submission.
- [dashboard] rc=2 with empty `error`; the board shows a failed resume with no cause.

## Loose ends
Whether the UI offered a "keep templates" control for a resume action (which would explain where the param came from) is not visible from the run record.

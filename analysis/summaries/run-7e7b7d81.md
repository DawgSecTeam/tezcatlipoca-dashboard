# run-7e7b7d81 — cde-2026 / scrim (failed, rc=1, 2026-11-24 03:46)

**One line:** The red-reachability gate failed because the harness passed `--admin-password` to `verify-competition.py` as `--admin-password=<redacted>` — argparse rejected the literal string.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 17 KB.
- Exit: `scrim/cli.py:218 stage_red` → `red_stage.py:297` → `verify_red_reaches_teams:59` → `RuntimeError: red reachability gate failed: red_identity, red_teams did not PASS (verify rc=2); … stderr: … verify-competition.py: error: argument --admin-password=<redacted> one argument`.
- The stderr tail shows argparse's usage dump ending in `[--red-identity] [--red-teams {own,all}] … comp_dir`.
- Also visible: `created missing inject 'CDE 2026 — Welcome, crew check-in' on the engine clock (open 08:51 due 09:21 close 09:51)`.

## What happened
The scrim invoked verify with an admin password argument built as `--admin-password=<redacted>` — the literal redaction placeholder — so argparse saw no value and exited rc=2, which the red gate then reported as "red01 cannot reach every team".

## Findings
- [harness] **A redaction step is corrupting the command line**: the password was replaced with the string `<redacted>` *inside the argv* rather than in the log. The gate's conclusion ("red01 cannot reach every team") is completely wrong — the check never ran.
- [harness] The failure is misattributed down a chain: argparse error → verify rc=2 → "red_identity, red_teams did not PASS" → "red01 cannot reach every team". Three layers of increasingly wrong inference.
- [harness] The run still created an inject on the engine clock (`Welcome, crew check-in`) before dying — a mutation on a range that never started.

## Loose ends
Where the `<redacted>` substitution happens (scrim CLI, a logging wrapper, or the runner's env redaction) is the single most valuable thing to locate; the same helper may be redacting values that are used, not just logged.

# run-e68ff29c — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 02:50)

**One line:** A resume whose traceback ends with only `[dashboard] failed rc=1` — no decisive error line in the log.

## Facts
- engine `main @ 590d6b5`; run.log 4 KB.
- First error block: the standard `create-competition.py` → `deploy_lib/cli.py:229` → `runner.py` chain.
- Second block: only `[dashboard] failed rc=1`.

## What happened
The resume died inside the deploy pipeline and the log's final exception text was not captured by the digest's error scan — either the traceback is truncated mid-frame or the failure was an exit without a raise.

## Findings
- [engine] **A failure whose log contains no exception line is the worst diagnostic class** (same as run-b3cf9c72): the operator sees frames and a rc, not a reason.
- [engine] The run is the earliest in the day's failure series (02:50) and precedes run-c7f1dde4's c3rberus backend timeout by 4 minutes — likely the same wall, but nothing in this log proves it.
- [dashboard] `error` empty.

## Loose ends
The truncated frames would name the phase; the digest cut them.

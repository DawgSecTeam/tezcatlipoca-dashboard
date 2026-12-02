# run-df2c49cf — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 10:26)

**One line:** Refused because another deploy already held the lock on the same workspace — with an unusually careful warning about `pkill -f`.

## Facts
- engine `main @ af0e9cb`; run.log ~600 bytes.
- Command: `create-competition.py --comp-dir run-4f8dce5f/comp --competition cde-2026 --from-phase 7 --yes --teams 2`.
- Exit: `ERROR: another deploy already holds the lock on …/run-4f8dce5f/comp — refusing to run concurrently. Find it with pgrep -af create-competition and kill that PID (never pkill -f: the pattern matches every concurrent session's deploy on the host), then confirm it is gone before retrying.` → rc=1.

## What happened
The workspace lock was held, so the resume refused. This is the per-workspace counterpart to the host-level engine lock of run-dcdf2759.

## Findings
- [engine] **Two lock scopes with two messages**: per-workspace (`another deploy already holds the lock on <comp dir>`) and host-level (`engine-<host>-<port>.lock held by pid …`). Both are well written; neither is checked before the queue accepts the run.
- [engine] The `pkill -f` warning is the kind of operational care the rest of the estate lacks — it should be a doc snippet, not buried in an error string.
- [dashboard] The run was accepted and failed in under a second; a submit-time lock probe would have refused it in the API.

## Loose ends
none

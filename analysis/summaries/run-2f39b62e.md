# run-2f39b62e — cde-2026 / scrim (failed, rc=1, 2026-11-24 04:48)

**One line:** An 8-box CDE-2026 scrim never reached T0: the pre-T0 fire test found apache2 on 192.168.156.4 already down from a previous aborted run, and refused the event after failing to restore it.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 8 KB, no `comp/` copy, no evidence tree.
- Pre-T0 verify: `isolation FAIL could not read FORWARD chain (rc=255)`, `injects FAIL`, everything else PASS/SKIP; `RESULT: FAIL`.
- Fire test: `/api/engine unreadable (10.0.0.253:80 Connection refused) — round loop unchecked`; then `WARNING apache2 on 192.168.156.4 is 'unknown' — a previous aborted run left it down; restoring before testing`.
- Exit: `RuntimeError: fire test: apache2 on 192.168.156.4 was already down (pre-existing outage) and could not be restored` (scrim/fire_test.py:168) → `[dashboard] failed rc=1`.

## What happened
The scrim began against a range left dirty by an earlier abort. Verify already failed on isolation (SSH to the engine returned rc=255, engine HTTP refused) and injects, but the harness continued into the fire test, which spent ~2 minutes attempting to heal web01's apache2 before raising. Nothing else ran; the range was left as found.

## Findings
- [engine] The fire test refuses the event on a pre-existing outage but takes **2 minutes of SSH retries** to decide, and its refusal text tells the operator to fix the box by hand (`./mybox … systemctl unmask apache2 …`) — a documented manual workaround inside an automated gate (`run.log`, fire_test.py:168).
- [engine] A previous aborted run is the root cause: `a previous aborted run left it down` — nothing between runs restores service state, and the scrim path has no pre-heal step.
- [engine] `isolation FAIL (rc=255)` and `injects FAIL` were known before the fire test; the run still proceeded and spent the budget. Failing checks are reported but do not gate the sequence.
- [dashboard] DB `error` is empty for this rc=1 run; the cause exists only in `run.log` (same as finding 7 of the ledger).

## Loose ends
Which aborted run left 192.168.156.4's apache2 down is not recorded in this dir; no `comp/` copy means the range identity is unrecoverable from here.

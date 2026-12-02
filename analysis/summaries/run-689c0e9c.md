# run-689c0e9c — scrim-one-light / redeploy (failed, rc=1, 2026-11-18 01:16)

**One line:** The C2-listener bring-up failure of run-3f552b26, eleven minutes later on the same boxes and same broken error formatter.

## Facts
- engine `prep-snapshot @ dcd5c9a`; run.log 4 KB.
- Exit: `redeploy-competition.py:225` → `mode_prepared` (`redeploy_reset_ops.py:188`) → `tlaloc_ops.bring_up_listeners:281` → `RuntimeError: the C2 listeners could not be brought up on red01 (l last):` + partial `/opt/tlaloc/tlaloc/cli.py:273 cmd_c2_prep` traceback.

## What happened
After the range was reset and red held, `python3 -m tlaloc c2-prep` died inside `ensure_listeners()` and the wrapper printed `(l last)` instead of the exception message.

## Findings
- [engine] `(l last)` is a slicing bug in the error formatting (`text[:-N]` style boundary landing at the wrong place), so the operator never sees the actual listener error. Reproduced in two runs 11 minutes apart on the same rev — deterministic.
- [tlaloc] `c2-prep` raises from inside `print(json.dumps(...))`, so a listener failure escapes as a traceback rather than `{"ok": false, "error": …}`; the CLI contract documented in tlaloc's README (every operator need is a subcommand) is not met for failures.
- [engine] Both runs leave the range reset-but-unarmable with no rollback, after stopping tlaloc — the worst position for a range to be in.

## Loose ends
The two failures (run-3f552b26, this) are 11 min apart on identical revs: either a transient listener fault or a persistent config problem on that red01.

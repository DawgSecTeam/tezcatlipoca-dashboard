# run-c6d0ab72 — scrim-one-light / scrim (failed, rc=1, 2026-11-16 18:23)

**One line:** The second `misconfig did not survive cloning everywhere` refusal, 12 minutes after run-883cc198, on the same range.

## Facts
- engine `prep-snapshot @ 6b4fec1`; run.log 21 KB.
- Exit: `scrim/cli.py:213` → `red_stage.py:253/91` → `RuntimeError: pre-T0 verify refused the event: gating FAILs: misconfig FAIL misconfig did not survive cloning everywhere (verify rc=1) … --allow-gate-fail telemetry,injects … not an event to start` → rc=1.

## What happened
Two scrims of one range on revs b410f18 and 6b4fec1, both refused for the same misconfig-survival failure. The range was reused between them.

## Findings
- [comp:scrim-one-light] **The misconfig does not propagate to clones deterministically**: same range, two attempts, same failure. Either the golden was re-converted without the vuln or the clone step skips the replant; `replant_goldens` exists as a deploy flag and is not used here.
- [engine] The second refusal proves the first was not transient — a repeated, deterministic gate failure the operator did not act on (the range should have been redeployed or the gate waived).
- [engine] `--allow-gate-fail` remains unused despite being named twice.

## Loose ends
Which machine(s) lacked the misconfig is stated in the verify body the digest truncated.

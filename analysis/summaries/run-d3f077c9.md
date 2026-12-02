# run-d3f077c9 — scrim-one-light / scrim (failed, rc=1, 2026-11-16 18:31)

**One line:** The scrim died on the engine template: `engine <ip> cannot import paramiko for the remote nakon deploy` — with the IP missing from the message.

## Facts
- engine `prep-snapshot @ d501422`; run.log 19 KB.
- Exit: `red_stage.py:238 plant_assume_breach` → `RuntimeError: engine  cannot import paramiko for the remote nakon deploy: its template predates the bake — rebuild the engine template (phase 2)`.
- Note the double space where the scoring IP should be: `engine  cannot`.

## What happened
The red-staging path needs to reach the engine box for a nakon deploy; the engine's Python lacks paramiko, so staging aborted. The message blames the template revision and tells the operator to rebuild it (phase 2).

## Findings
- [engine] **A build-once asset defect invalidates an entire class of runs**: if the engine template predates the paramiko bake, every scrim on every range using it fails at red staging. The fix (rebuild in phase 2) is a deploy, not a re-run.
- [engine] The IP interpolation is empty (`engine  cannot`), so the operator cannot tell which engine box.
- [engine] This is the 5th distinct pre-T0 scrim failure mode in 90 minutes on this competition (misconfig ×2, C2 seed ×1, paramiko ×1, plus a redeploy) — the range was in a rolling failure state all evening.

## Loose ends
Whether the engine template was in fact stale (the message asserts it) — the verify's `templates: engine 0d7b38877b48` hash would confirm against a known-good bake.

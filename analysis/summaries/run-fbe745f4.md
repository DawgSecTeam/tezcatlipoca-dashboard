# run-fbe745f4 — cde-2026 / scrim (failed, rc=1, 2026-11-13 23:28)

**One line:** Pre-T0 verify refused the event on `packet_creds FAIL` — the first appearance of that gate in the estate.

## Facts
- engine `main @ 7ee90fd`; run.log 18 KB.
- Exit: `scrim/cli.py:214` → `red_stage.py:292/91` → `RuntimeError: pre-T0 verify refused the event: gating FAILs: packet_creds FAIL (verify rc=1). Fix the range, or name acceptable failures with --allow-gate-fail telemetry,injects …` → rc=1.

## What happened
The packet's credentials did not work on the range, so the event was refused before T0. Same refusal family as run-883cc198 (misconfig), run-8b3462ff (injects), run-46f88c2d (services).

## Findings
- [comp:cde-2026] **`packet_creds` adds a fifth gate that can refuse an event** (with misconfig, injects, services, pins). Each gate is individually precise but the combination means a seven-box range must be perfect in five dimensions before a rehearsal can start.
- [engine] `packet_creds FAIL` carries no detail (no account, no box) — the least informative of the refusal gates.
- [engine] `--allow-gate-fail telemetry,injects` is the documented waiver and is never used; the estate chose 8 cancels over waiving one gate.

## Loose ends
Which credential in `packet.md` failed to authenticate — the verify body would name it, but the refusal only quotes the gate.

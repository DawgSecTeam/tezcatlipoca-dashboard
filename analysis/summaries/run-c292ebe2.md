# run-c292ebe2 — snap-trial-c2 / redeploy (succeeded, rc=0, 2026-11-23 22:19)

**One line:** The second of three identical one-box redeploys, two minutes after run-b3506024, on the same box and vmid.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 1 KB; acts on run-83cdabc5's workspace.
- `team1/web01 1710 192.168.151.4 [tz-base, tz-ready] [tags comp-snap-trial-c2, run-79d9e5cd]`; 3 VM rollbacks.
- `/api/login` after 3 attempts; `Prepared: 3 VM(s)` / `Redeployed 1 box(es)` → rc=0.

## What happened
A second reset of the same box 2 minutes after the first, with identical steps and one fewer engine attempt.

## Findings
- [engine] Positive control; the three-run sequence (3, 4, 5 attempts) shows the readiness loop is idempotent and self-consistent.
- [dashboard] Two redeploys 2 minutes apart on one range — no dedupe or in-flight guard on the action (same class as four `start`s on snap-trial, run-982cbf1a).
- [comp:snap-trial-c2] Repeated resetting of a single box that predicts nothing: the box is fine, the competition's gate shape is the problem.

## Loose ends
none

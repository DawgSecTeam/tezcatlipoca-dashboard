# run-f9b92d32 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 20:59)

**One line:** The sixth and last `fetch-source probe saw nothing from 192.168.127.4 — script server down? ('')` of that day.

## Facts
- engine `main @ 200b3d9`; run.log 5 KB.
- Exit: `phases/final.py:103` → `c3rberus_ops._probe_fetch_source` → `RuntimeError: fetch-source probe saw nothing from 192.168.127.4 — script server down? ('')`.
- 12 minutes after run-ffc3e740's vmid collision and 6 minutes before run-885700eb's identical collision.

## What happened
Six failures against one address in one day, and this one lands between two collision refusals — the range's phase-7 attempts were cycling between two blockers.

## Findings
- [engine] **192.168.127.4 is the estate's most-failed probe target** (6 runs); the probe's message never says what it fetches or from where.
- [engine] `('')` empty NAT again — the one field that would explain the network path is never populated.
- [engine] The day's cde-2026 resume attempts alternate between vmid collisions, c3rberus staging failures, lock refusals and 8 cancels: no single fix would have unblocked it, but c3rberus staging + the fetch probe would cover the majority.

## Loose ends
none

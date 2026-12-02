# run-a3fd8cc8 — snap-trial / start (failed, rc=1, 2026-11-13 13:49)

**One line:** A `start` failed because red01 (10.0.0.249) had no route at all when the day-0 seed ran: `ssh: connect to host 10.0.0.249 port 22: No route to host`.

## Facts
- engine `prep-snapshot @ c225f0c`; run.log 1 KB.
- Exit: `competition-ops.py:43` → `quotient/lifecycle_ops.py:104 cmd_start` → `tlaloc_ops.deploy_implants:781` → `_seed_and_prove:862` → `RuntimeError: the day-0 seed failed on red01 10.0.0.249: ssh: connect to host 10.0.0.249 port 22: No route to host`.
- Occurred between two *successful* starts on the same range (run-982cbf1a 13:41, run-8d4f0dfc 14:29).

## What happened
Eight minutes before this failure the same start worked; eight minutes after it worked again. At 13:49 red01 was unreachable, so the start aborted mid-way.

## Findings
- [engine] **No retry or preflight on red01 reachability in `start`**: the seed is the first SSH-dependent step and its failure kills the lifecycle action. The deploy and redeploy paths both wait for red01; `start` does not.
- [engine] The failure leaves the competition in an unknown half-started state (`start` had probably already called competition/start before seeding — the log does not say).
- [engine] Same box, same range, minutes apart: this is a transient that a single retry would have absorbed.

## Loose ends
Whether the competition clock had already started when the seed failed — the log's last line is the traceback, not the HTTP calls.

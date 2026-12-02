# run-b3cf9c72 — cde-2026 / scrim (failed, rc=1, 2026-11-13 15:08)

**One line:** A CDE-2026 scrim on the rev that later went GREEN: verify passed fully at 15:08, the fire test started, and the run still failed.

## Facts
- engine `main @ aa425b4` — the rev of the estate's first GREEN CDE scrim (15:26, 18 minutes later).
- Verify: `RESULT: PASS — competition looks healthy` with `isolation PASS 192.168.127.4->192.168.128.4:22 blocked, target live, control ok`, `injects PASS`, `round_loop PASS`, `plant_coverage PASS`.
- Fire test began: `fire test unit: httpd on 192.168.127.4 (port 80)` then SSH steps at 15:09:14-15:09:46.
- Exit: `[dashboard] failed rc=1` — no traceback block in the digest's first two.

## What happened
Everything verifiable passed, the fire test started and then the run ended rc=1 without a recorded exception in the digest's error scan. The success 18 minutes later suggests an operator-corrected transient.

## Findings
- [harness] **A rc=1 with no decisive error line**: the digest's error scan found only `[dashboard] failed rc=1`; the cause is somewhere in a 4 KB log that has no exception. A failure that prints no reason is worse than a guessed one.
- [harness] The fire test is the last step before T0 and the run died inside it; the 15:26 GREEN run is the retry, so this is the "first attempt fails, second works" pattern at the T0 boundary.
- [engine] `isolation PASS` with an explicit probe result (`192.168.127.4->192.168.128.4:22 blocked, target live, control ok`) is the only run in the estate where isolation proves both directions — worth making standard output.

## Loose ends
The actual fire-test failure line (if any) is in the 4 KB log body the digest truncated beyond the tail.

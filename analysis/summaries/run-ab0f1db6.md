# run-ab0f1db6 — tiny-linux / verify (failed, rc=1, 2026-11-24 09:59)

**One line:** The fourth tiny-linux verify: portal now PASSes, everything green except the same missing `lnx01-http` pin.

## Facts
- engine `prep-snapshot @ 5142f20`; run.log 3 KB; acts on run-07e71092's workspace (the deploy that succeeded at 09:57).
- Summary: `logins PASS`, `services PASS`, `pins_registered FAIL missing: lnx01-http`, `isolation PASS`, `portal PASS`, `round_loop PASS engine paused`, `plant_coverage PASS`.
- Exit: `[dashboard] failed rc=1`.

## What happened
Same sole failure as run-9ecd3fc6 two minutes earlier and run-36b1a469 half an hour before: `lnx01-http` is never registered.

## Findings
- [comp:tiny-linux] **`lnx01-http` is a phantom pin** — four verifies across three revs and two deploys fail on exactly it. The competition definition declares a service the deploy never registers; either the port/name in `Compfile` is wrong or registration is gated on something that never happens.
- [engine] `services PASS UP (query ok)` while `pins_registered` misses `lnx01-http` — the scorer sees a service the pin table does not; the two "is it scored" checks disagree.
- [dashboard] Three verifies of one range in 30 minutes (09:27, 09:30, 09:59) produced the same rc=1 — a queue-level retry loop on a deterministic failure.

## Loose ends
Whether `lnx01-http` was ever registered in an earlier deploy (run-6b88102d) — if yes, this is a regression in the deploy.

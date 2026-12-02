# run-de707df2 — tiny-linux / verify (failed, rc=1, 2026-11-24 10:01)

**One line:** The fifth tiny-linux verify, same sole failure: `pins_registered FAIL missing lnx01-http`, everything else PASS.

## Facts
- engine `prep-snapshot @ 5142f20`; run.log 3 KB; acts on run-07e71092's workspace.
- Summary: `logins PASS`, `services PASS UP`, `pins_registered FAIL missing: lnx01-http`, `isolation PASS`, `portal PASS`, `round_loop PASS engine paused`.
- Exit: `[dashboard] failed rc=1`.

## What happened
The fifth verify in 34 minutes on one range, all failing on `lnx01-http`. The queue kept submitting verifies.

## Findings
- [comp:tiny-linux] The phantom pin is now confirmed 5× across 3 revs and 2 workspaces — this is a competition-definition defect, not a deploy flake.
- [dashboard] **Five verifies of one range in 34 minutes** (09:27, 09:30, 09:59, 10:01, plus the deploy at 09:57) with identical results: no dedupe, no backoff, and the failures are indistinguishable in the API (`error` empty).
- [engine] `round_loop PASS engine paused` on a held range again — verify cannot pass while held (ledger finding, run-36b1a469).

## Loose ends
Whether `lnx01-http` is registered only after a `start` (the injects check says clock-not-started is a SKIP; pins may behave the same) — if so, verify-on-a-held-range is simply the wrong operation and should say so.

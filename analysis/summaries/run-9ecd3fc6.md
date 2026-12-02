# run-9ecd3fc6 — tiny-linux / verify (failed, rc=1, 2026-11-24 09:27)

**One line:** The third tiny-linux verify in the estate, failing only on `pins_registered: missing lnx01-http` while everything else — including the portal — now passes.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 3 KB; acts on run-07e71092's workspace.
- Summary: `logins PASS`, `services PASS UP (query ok)`, **`pins_registered FAIL missing: lnx01-http`**, `isolation PASS`, **`portal PASS`** (unlike run-36b1a469's portal FAIL), `round_loop PASS engine paused`, `plant_coverage PASS`.
- `[dashboard] failed rc=1`.

## What happened
Two hours after run-36b1a469, the same range verifies with the portal up and only the pin missing. The difference between the two runs is one deploy (run-07e71092 succeeded at 09:57... i.e. after this verify).

## Findings
- [comp:tiny-linux] **`lnx01-http` is a declared pin nothing registers** — reproduced across two verifies and a deploy (run-36b1a469 09:30, this 09:27, deploy 09:57). Either the service definition names a port the box does not serve or the pin registration list is stale in the comp.
- [engine] `round_loop PASS engine paused` alongside `pins_registered FAIL` again: a held range cannot verify clean (ledger finding, run-36b1a469).
- [dashboard] rc=1, error empty; and the verify ran **before** the deploy that was supposed to create the range (09:57) — the queue accepted a verify against a workspace that was being rebuilt.

## Loose ends
Whether the verify at 09:27 targeted the previous range (run-6b88102d) or the pending one — the workspace param says run-07e71092 whose deploy succeeded later.

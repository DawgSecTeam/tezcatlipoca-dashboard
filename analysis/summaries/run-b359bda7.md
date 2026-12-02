# run-b359bda7 — scrim-one-light / destroy (succeeded, rc=0, 2026-11-17 17:46)

**One line:** A destroy that `destroyed 0` resources, warned that the engine was unreachable, and still returned rc=0 "estate clean".

## Facts
- engine `prep-snapshot @ 9dcab31`; run.log 3 KB; acts on run-266f3100's workspace.
- `[portal] ok — portal not deployed`.
- `[engine_capture] warned — engine capture failed (ConnectionError … 10.0.0.254:80 … [Errno 113] No route to host)`.
- Artifacts: `absent=2, ok=0, skipped=4 (files=2)`; `[red01] skipped — this run recorded no red01`.
- Tag guard skipped 1472/1473 (`comp-cde-2026;run-808cfc2c`); **`[estate] ok — destroyed 0`**.
- Not touched: 1150/1151/1152/1140.

## What happened
The workspace's recorded estate had nothing left to destroy (its resources were already gone), the engine was unreachable, and the run declared success — the exact shape the README calls `teardown_failed` when VMs are gone and the destroy is non-zero, except here it is zero.

## Findings
- [engine] **`destroyed 0` + unreachable engine + rc=0** is a success on an estate that may have been destroyed by someone else: nothing proves this run reclaimed anything. The board's `retired` state depends on this rc=0.
- [engine] `[engine_capture] warned` for an unreachable engine is the right severity (the round loop is gone with the box) but the operator cannot tell whether the range was already torn down or destroyed by a peer.
- [engine] The tag guard again protects 1472/1473 from a cde-2026 owner — the tag system is the only thing separating overlapping ranges.

## Loose ends
Who destroyed run-266f3100's VMs before this run — the estate document says zero resources, so the ownership proof is gone.

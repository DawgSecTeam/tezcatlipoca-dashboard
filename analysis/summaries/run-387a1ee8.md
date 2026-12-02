# run-387a1ee8 — scrim-one-light / destroy (succeeded, rc=0, 2026-11-17 16:59)

**One line:** A destroy that returned rc=0 and "estate clean" while leaving 5 templates from an older run of the same competition untouched and skipping its own red01 artifacts.

## Facts
- engine `prep-snapshot @ 787d509`; run.log 3 KB; acts on run-f49df7ec's workspace.
- Artifacts: `absent=1, failed=0, ok=3, sealed=0, skipped=3, unreachable=0` (files=4); archived to `~/.tezcatlipoca/automated-tests/comp/run-fcf6ad15`.
- `[red01] skipped — this run recorded no red01 — nothing was staged`.
- Destroyed 4: `engine quotient-engine`, bridges `vmbr152`, `vmbr153`, `vmbrRfcf6ad15`.
- Kept: `engine-template 3440` (this run) — **not touched**: `golden-win02 1150`, `engine-template 1140`, `golden-db01 1152`, `golden-web01 1151`, all labelled `same competition, DIFFERENT run`.

## What happened
The teardown did its own ownership set correctly and then, by design, declined to touch five VMs of the same competition from an earlier run. The result is rc=0 success and a Proxmox node holding template generations from ≥ 2 runs of one competition.

## Findings
- [engine] `same competition, DIFFERENT run — not touched` is correct and safe but there is **no reaper**: orphaned goldens/engine templates accumulate across attempts (batch C1 finding 3 counts 2 engine-template generations and 4 goldens for cde-2026, vmids 1418/2546 and 1428-31; this run adds scrim-one-light 1140-52 next to 3440).
- [engine] Artifact collection reports `absent=1` and `sealed=0` on a run that succeeds — evidence loss is a normal outcome of a destroy, not an error (ledger finding 18).
- [engine] `[red01] skipped — this run recorded no red01` on a scrim-one-light range that certainly had a red01 in the parent deploy: the destroy acts on the workspace, and the workspace's red01 record was absent, so the red side of this range was never collected.

## Loose ends
Whether vmids 1140-1152 belong to a still-live range (run-84f36292 records exactly 1140/1150-1152) or are pure orphans — the archive decision benefits from knowing which.

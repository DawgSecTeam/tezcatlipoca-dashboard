# run-017cac40 — vyos-smoke / destroy (succeeded, rc=0, 2026-11-24 08:03:56 local)

**One line:** Dashboard **auto-reclaim** (`--teams-only`) of the vyos-smoke workspace `run-2bb18c7f` after that deploy failed rc=1; team boxes + engine + bridges destroyed, templates kept, clean in 36 s.

## Facts
- Driver + rev: `destroy-competition.py --comp-dir …/runs/run-2bb18c7f/comp --yes --teams-only`, engine `origin/prep-snapshot @ a89c0faf6d6b` (`run.log:1-2`). DB params: `teams_only: true`, `reason: "auto-reclaim after run-2bb18c7f failed (rc=1)"`, stage `teardown`, 08:03:56 → 08:04:32, rc=0.
- State doc names the competition `vyos-smoke-2026-10-08` while the DB `comp_id` is `vyos-smoke` (`run.log:11` vs the row).
- Target `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.252`; 1 team, 2 box types `fw01 — vyos-provision`, `web01 — base-ubuntu24.04`; Mode "teams-only (templates kept)" (`run.log:10-16`). Ownership `['comp-vyos-smoke-2026-10-08','run-1ac25688','tezcatlipoca']` (`run.log:21`).
- Artifacts `absent=1 ok=5 skipped=3 (files=6)`; `[red01] skipped — this run recorded no red01 — nothing was staged` (`run.log:32-36`).
- Exit path (`run.log:55-60`):
  ```
    estate clean for this ownership set.
  Infrastructure for 'vyos-smoke-2026-10-08' destroyed; estate verified clean.
  [dashboard] succeeded rc=0
  ```

## What happened
Evidence collected first (portal not deployed; scoreboard capture warned), no red01 existed because the failed deploy never staged red, then 6 objects destroyed: team1-fw01 1790, team1-web01 1791, quotient-engine 3340 and bridges vmbr159/vmbrW159/vmbrR1ac25688. Golden-web01 3491 and engine-template 3480 deliberately kept for the next run.

## Findings
- [dashboard] Auto-reclaim after a failed deploy ran **`--teams-only`** and printed "templates kept for THIS competition's next run" (`run.log:16,53-54`) — this **contradicts** `known-issues: "A failed deploy's reclaim throws away the templates it built"`: the reclaim path now preserves goldens/engine-template.
- [engine] Cross-competition vmid collision: `Skipping pre-stop of team1-web01 (vmid 1721) … tags 'comp-scrim-one-light;run-166a1729' miss the expected ownership set` (`run.log:37`). The allocator handed this vyos-smoke state a vmid already live under scrim-one-light run-166a1729 — the same vmid 1721/1722 pair the cde-2026 teardown had to skip in `run-0f3d3223/run.log:47-48`. Tag matching is the only thing protecting those boxes.
- [engine] Same teardown scoreboard null: `services/1: empty response body (null)` (`run.log:25-26`) — recurring across `run-00ce4c7d`, `run-1a114c1b`.
- [dashboard] The `reason` string exists only in the DB params; `run.log:2` shows the plain command line, so the operator's log never says this was an automatic reclaim.
- [comp:vyos-smoke] State/DB identity drift (`vyos-smoke-2026-10-08` vs `vyos-smoke`) makes log grep by comp id miss the range.

## Loose ends
The failure it reclaims (`run-2bb18c7f`, rc=1) is not in this batch; its cause is unproven from this dir.

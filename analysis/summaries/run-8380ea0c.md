# run-8380ea0c — tiny-linux / redeploy (succeeded, rc=0, 2026-11-24 09:59)

**One line:** A one-box tiny-linux redeploy that printed the box's snapshots and tags, rolled 3 VMs back, and had the engine answer in 2 attempts.

## Facts
- engine `prep-snapshot @ 5142f20`; run.log 1 KB; acts on run-07e71092's workspace.
- `1 of 1 box(es) selected: team1/lnx01 vmid 1790 192.168.159.2 [snapshots: tz-base, tz-ready] [tags: comp-tiny-linux, run-fe18b9ea]`.
- Rolled back `team1-lnx01`, `red01`, `engine`; `/api/login responded (after 2 attempt(s))`; `tlaloc.service stopped and disabled`.
- Exit: `Prepared: 3 VM(s)` / `Redeployed 1 box(es)` → rc=0.

## What happened
The cleanest possible redeploy: one box, two engine attempts, all three VMs verified. Note the tags name `run-fe18b9ea` while the workspace belongs to `run-07e71092` — the box carries the *deploy's* run id, not this redeploy's.

## Findings
- [engine] Positive control. The `[snapshots: …] [tags: …]` line makes this the best-documented redeploy in the estate.
- [engine] `tlaloc.service stopped and disabled` but no `C2 listeners reconciled` line — this rev (5142f20) does not re-arm the C2 on a held range, unlike 1fa29da (run-476338cc). A behaviour change across revs that no doc mentions.
- [engine] `3 VM(s)` vs `1 box(es)` again — consistent and defensible here.

## Loose ends
Whether the missing C2 reconcile on this rev leaves the range unstartable after a redeploy; run-74c68412 (same rev) tears down without ever starting again.

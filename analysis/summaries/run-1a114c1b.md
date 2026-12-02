# run-1a114c1b — scrim-one-light / destroy (succeeded, rc=0, 2026-11-17 17:28:52 local)

**One line:** Dashboard **auto-reclaim** (FULL) of the scrim-one-light workspace `run-f77e1007` after that deploy failed rc=1; the estate record held only engine + bridges, so a tag-driven **leftover sweep** destroyed the two goldens and the run reported "clean" in 54 s.

## Facts
- Driver + rev: `destroy-competition.py --comp-dir …/runs/run-f77e1007/comp --yes`, engine `origin/prep-snapshot @ c299b836d0a1` (`run.log:1-2`). DB: stage `teardown`, 17:28:53 → 17:29:46 (54 s), rc=0, params `reason: "auto-reclaim after run-f77e1007 failed (rc=1)"`.
- Target `… tpl=955 engine-mgmt=10.0.0.252`; state says 2 teams / 3 box types (`win02` base-windows-server, `web01`/`db01` base-debian13-lite); Mode **FULL (templates destroyed)** (`run.log:10-18`). Ownership `['comp-scrim-one-light','run-2bb99f4a','tezcatlipoca']` (`run.log:23`).
- Artifacts: `absent=1, ok=5, skipped=3 (files=6)`, **no `Verdict` line** → the failed deploy never produced a harness verdict (`run.log:34-37`). `[red01] skipped — this run recorded no red01 — nothing was staged` (`run.log:38`).
- Exit path (`run.log:43-65`):
  ```
    destroyed engine quotient-engine
    destroyed engine_template engine-template
    …
    Leftover sweep: 2 VM(s) carrying this deploy's full ownership set (…) — destroying (4 workers)...
      swept golden-web01 (vmid 3451) on proxmox
      swept golden-db01 (vmid 3452) on proxmox
    [estate] ok — destroyed 5
  ```

## What happened
Teardown found essentially nothing in the estate record except the engine, engine-template and 3 bridges — no team boxes, no red01, and goldens absent from the recorded list. It destroyed the recorded objects, then swept by tag and found `golden-web01`/`golden-db01` carrying this deploy's full ownership set, destroying them too, and reported clean. Four other-run templates (1140-1152) were noted and left.

## Findings
- [engine] The estate record and the node disagreed: two goldens with the correct ownership tags were **not in the recorded list** and only the leftover sweep removed them (`run.log:49-52`). Whatever wrote the state after golden creation lost those entries — same failure family as `run-08266fee` (state written by a different deploy).
- [dashboard] Auto-reclaim of a failed deploy ran in **FULL mode** (`run.log:18`, "templates destroyed") — this **confirms** `known-issues: "A failed deploy's reclaim throws away the templates it built"`; contrast `run-017cac40` (7 days later) where the same auto-reclaim path used `--teams-only`. The reclaim mode changed between revs, or depends on the failed action.
- [engine] Recurring scoreboard capture nulls, doubled for 2 teams: `services/1: empty response body (null)` + `services/2: …` with `[engine_capture] ok … (2 capture error(s))` (`run.log:26-29`); same line once each in `run-00ce4c7d:25-26`, `run-017cac40:25-26`.
- [engine] Cross-comp vmid collision again: `Skipping pre-stop of team1-{db01,web01} (vmid 1473, 1472) … tags 'comp-cde-2026;run-808cfc2c'` (`run.log:39-40`) — cde-2026 boxes sitting at the vmids this scrim's state expects.
- [dashboard] The reclaim's `reason` is in the DB params only; `run.log:2` shows a bare `--yes`, so the operator's log reads as an unexplained full destroy of a range nobody remembers starting.

## Loose ends
Why `run-f77e1007` failed rc=1 (its own dir, outside this batch) and why no team boxes were recorded — a phase-3-or-earlier death is the likely shape given red01 was never staged.

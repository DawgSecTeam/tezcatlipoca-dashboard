# run-83cdabc5 — snap-trial-c2 / deploy (succeeded, rc=0, 2026-11-23 21:23)

**One line:** A one-box deploy for the frozen-C2-matrix trial succeeded in 31 min and was then scrimmed three times in place; all three rounds failed their red/blue gates, ending in NO INTERACTION.

## Facts
- engine ref `prep-snapshot` @ `1fa29da8cc01`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (151); scoring vmid 3300; mgmt 10.0.0.250; comp is `red.c2_engine sliver`, `red.c2_prep_transports https,dns`, `assume_breach_depth 2`.
- DB: created 21:23:58, started 21:23:59, ended 21:54:33 → **1835 s**; `rc=0`, `stage='phase 8/8 seed'`.
- Phases: p1 21:24:20, p2 21:24:20, p3 21:39:31, p4 21:40:13, p5 21:44:19, p6 21:44:20, p7 21:44:30, p8 21:54:17.
- Exit path (`run.log:2888`): `[dashboard] succeeded rc=0`; tail `snap-trial-c2 is live`, `START HELD`, `Admin login: ...` (credentials printed to stdout; not copied here).
- Deploy-time log `[4] wait_boxes_ssh 24.7s / snapshot 12.3s / apply_team_boxes 11.7s / prep_apt 7.5s / reensure_services 5.7s`.
- Scrim rounds on the same workspace (set ids `run-79d9e5cd`, `-run2`, `-run3`; worktree `.../manual-flash/engine`; revs `1fa29da`; created 22:02:23 / 22:30:01 / 22:44:24; `duration_min 8`; all with event/T0 + teardown phases):
  - `run-79d9e5cd` — **NOT READY** 6+/4-/na2, 45 red events: takedowns 1, tactics 9, restore_reactions 0/3 FAIL, blue cycles_rc0 1/2 FAIL, restorations 1/2 FAIL, notebook 6/10 FAIL, max down 1.
  - `-run2` — **NOT READY** 6+/4-/na2, 46 events: takedowns 1, restore_reactions 0/3, cycles 1/2, restorations 1/2, notebook 2/10, max down 2.
  - `-run3` — **NO INTERACTION** 6+/4-/na2, 47 events: takedowns 1, restore_reactions 0/3, cycles **0 of 0 logged (1 cut by event window)**, restorations 0/2, notebook 1/10, max down 2.
- Every round: takedown spread 100% on `web01` (1 of 1), `explicit blue_restore events` 1, 1, 0.
- Estate teardown ran 23:05:39: `red01 vmid 3460` destroyed, `[estate] destroyed 6`, resources `[]`.

## What happened
The deploy itself is the healthiest thing in this run: 31 min, all 8 phases, one golden (`web01` 3450), a frozen Sliver matrix prepped over https+dns, `START HELD`. The trial then ran three short (8 min) scrim rounds against that same range without tearing it down between rounds. In each round red produced exactly one takedown on `web01` and 9 distinct tactics, blue logged at most one successful cycle and one restoration, and red never reacted to a restore. Round 3's event window cut the only blue cycle that had started, so nothing was logged at all and the verdict dropped to NO INTERACTION ("blue never engaged"). Teardown then destroyed only 6 resources — the whole one-box range plus template — and cleared the estate.

## Findings
- [tlaloc] Red flattens to one takedown per round on a single host and never re-kills after blue restores: `restore_reactions 0` in all three rounds while 1, 1, 0 explicit `blue_restore` events were seen (`INTERACTION.md` §Red in each set). On a one-box range `red.c2_implant_spread` has only one target, so 1 takedown may be the ceiling — the gate still demands >=1 and passes, but rotation health is 100% one target across 3 rounds.
- [harness] The 8-minute window repeatedly cut the event before blue could log a second cycle (`-run3`: "cycles rc=0: 0 of 0 logged ... cut by the event window: 1"), turning an otherwise-scorable round into NO INTERACTION; the trial's own premise ("three rounds") is not achievable at `duration_min 8` with this cycle time.
- [harness] Round 1 and round 2 keep **separate evidence sets** with distinct arm/prepared fingerprints (`-run2`, `-run3`) but the estate carries only one `run_id` (`run-79d9e5cd`) and one teardown block, so the per-round reset (the actual deliverable of `snap-trial-c2`) is not recorded per round anywhere the dashboard reads.
- [comp:snap-trial-c2] The Compfile declares the same vmid block as `scrim-one-light` (engine 3300, engine-template 3440, goldens 3450-3459, red01 3460) — both comps deployed on those vmids within 3 days (`comp/Compfile`), so the "own slots, checked free" comment is stale.
- [dashboard] The dashboard holds a single `deploy` row (`succeeded`, rc=0) for a range whose three scrim rounds returned NOT READY ×2 and NO INTERACTION; the verdicts exist only inside the deploy's `comp/.automated-tests/`, whose `index.json` even writes `"comp": "comp"` instead of the competition name.
- [dashboard]/[harness] `index.json`'s `"comp": "comp"` appears in every set in this batch — the field is being filled from the workspace path segment (`comp/`), so any UI keyed on it shows the literal string "comp".

## Loose ends
- Round 1 (`run-79d9e5cd`) has `teams=1` but the digest's gate table shows `max_simultaneous_down 1` while `-run2` shows 2 — same range, different reading; I could not tell whether that is pacing or a measurement difference.
- The round reset is claimed to reuse the frozen matrix; nothing in the logs proves the second/third arms reused the payloads rather than rebuilding (the INTERACTION reports do not mention build time). That is the one thing this trial exists to prove.

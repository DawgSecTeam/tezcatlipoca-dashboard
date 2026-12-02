# run-b3a3cb12 — scrim-one / deploy (succeeded, rc=0, 2026-11-25 02:06)

**One line:** The 6-box pfSense/AD `scrim-one` deploy succeeded in 46 min with red01 staged but unstarted, then two scrim rounds ran on it: red did well, blue logged nothing, verdicts NOT READY then NO INTERACTION.

## Facts
- engine ref `prep-snapshot` @ `e45a36261441`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (158); scoring vmid 3320; mgmt 10.0.0.253; comp has `firewall_dnat` (4470→10.0.0.242, 80→10.0.0.242), `red.engine tlaloc`, `red.c2_engine mythic`, `red_yaml red-sustained.yaml`.
- DB: created 02:06:46, started 02:06:48, ended 02:53:16 → **2789 s**; `rc=0`, `stage='phase 8/8 seed'`.
- Phases: p1 02:07:01, p2 02:07:01, p3 02:08:25, p4 02:09:36, p5 02:20:56, p6 02:22:15, p7 02:23:29, p8 02:51:28.
- Exit path (`run.log:442`): `[dashboard] succeeded rc=0`; tail is `scrim-one is live`, `START HELD`, `Inject login: ... (12 inject(s) created at start)` (credentials not copied).
- Red at deploy time: `red01: cloning vmid 1660 from template base-ubuntu24.04 (vmid 955)` (`run.log:339`), `tlaloc: staged on red01 (10.0.0.242) — no implant deployed` (`:344`), `unit installed ... NOT started, and NOT enabled` (`:345`), `red01 prepared on 10.0.0.242 — competition-ops.py start deploys the implants` (`:346`).
- Preflight note: `red01 IP 10.0.0.242 — UNVERIFIED (230, 231, 234 have no agent); proceeding because the Compfile sets it explicitly` (`run.log:25`).
- Deploy-time warnings: `[02:51:14] trail wipe: red01 world.json did not parse — wipe runs WITHOUT an artifact skip-list` (`run.log:368`); `prepared: restore point fingerprinted (boxes, engine, red01)` (`:401`).
- Scrim rounds (sets `run-62e2a652`, `run-62e2a652-run2`; `manual-flash` worktree; rev a6cf536 / 96fb596; created 02:56:25 / 03:42:23; `duration_min` 8 / 8; both with event/T0 + teardown):
  - `run-62e2a652` — **NOT READY** 8+/4-/na0, 79 red events: takedowns **9**, min team 9, restore_reactions **4 PASS**, tactics 8, Windows footholds 2, max down 6, **blue cycles_rc0 0**, **restorations 0**, **injects 0**, **notebook 0**, timeouts 0.
  - `run-62e2a652-run2` — **NO INTERACTION** 7+/5-/na0, 77 events: takedowns 6, restore_reactions 0, max down 7, blue 0/0/0/0, "1 cycle cut by the event window".
- Estate teardown 03:59:43: `red01 vmid 1660` destroyed, `[estate] destroyed 18`, resources `[]`.

## What happened
The deploy built the full 6-box AD estate behind pfSense, staged tlaloc on a freshly cloned red01 (vmid 1660, 10.0.0.242), installed the unit and explicitly left it disabled because the range is `--hold-start`. It fingerprinted the restore point and held. The first scrim then ran a real event: red took 9 services down over both Windows and Linux boxes, max simultaneous down 6, 4 restore-reactions (that gate passed), and blue produced **zero** successful cycles, zero restorations, zero inject submissions and zero notebook entries. The second round was shorter and red did 6 takedowns with no restore reactions; once again blue logged nothing and the verdict fell to NO INTERACTION. Teardown then destroyed 18 resources and red01 and cleared the estate. Only the deploy has a dashboard row.

## Findings
- [harness] Blue is entirely inert in both rounds — `cycles_rc0 0`, `restorations 0`, `injects 0`, `notebook 0` (`INTERACTION.md` §Gates in both sets) — while the deploy had created 12 injects at start. A whole competition's blue side produced nothing across 2 rounds; the harness reports this as NO INTERACTION on round 2 rather than flagging the blue agent as broken.
- [harness] Round 1 passes `restore_reactions 4` with `explicit blue_restore events: 5` while claiming `restorations 0` — red is re-killing targets that blue never restored, i.e. the restore-reaction heuristic is counting >=15-min re-kills, not reactions (`INTERACTION.md` §Red, "from re-kills; no scoreboard series"). The gate can be satisfied without any blue restore.
- [engine] `red01 world.json did not parse` during the trail wipe, so the wipe ran without the artifact skip-list (`run.log:368`) — the same class of cleanup risk as known-issues' template destruction, just on the red01 evidence path.
- [engine] red01 was cloned on vmid 1660, which the Compfile's own comment identifies as the `c2-prep` VM that "hung 70+ minutes on 11-11" (`comp/Compfile`); the same vmid is now doing double duty as red01 and as the Mythic c2-prep host, so a teardown/claim mistake there has two meanings.
- [comp:scrim-one] `firewall_dnat 4470->10.0.0.242` forwards to red01's address, not a team box — on a comp whose scenario says the firewall "routes all team traffic" and is "infrastructure, not a target", that DNAT entry points the firewall at the red agent.
- [dashboard] Deploy ✓ but no row for either scrim round; the only queryable artifact is `deploy succeeded`, so the dashboard shows a green run for a range where blue never executed a single cycle.
- [dashboard] `comp/.automated-tests/index.json` again records `"comp": "comp"` for both sets (batch-wide), and the estate's `teardown.artifacts.test_dir` points at `run-62e2a652-run2` while `teardown.run_id` says `run-62e2a652` — the two ids name different rounds of the same range.

## Loose ends
- The "1 cycle cut by the event window" in round 2 plus 8-min `duration_min` suggests the rounds are too short to let blue finish anything; but with 0 cycles in both a 30-min round, that explanation is weak — blue looks absent, not slow.
- Whether red01's disabled `tlaloc.service` was ever released by the scrims is not recorded in the estate; the teardown destroyed the VM, so the answer is moot for this range but not for a reused one.

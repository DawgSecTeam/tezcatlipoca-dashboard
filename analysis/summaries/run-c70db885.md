# run-c70db885 — scrim-one-light / deploy (succeeded, rc=0, 2026-11-23 16:42)

**One line:** A clean 2-team deploy that took 81 min — 51 of them tlaloc preparation — and left the held range live; the 10-minute scrim another run attached 38 min later scored 0 (FAILED RUN).

## Facts
- engine `main` @ `337e69994b81`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 2 teams (152,153); `scoring_vmid=3300`; mgmt 10.0.0.254; `--hold-start`.
- DB: created 16:42:25 → ended 18:03:44 = **4878 s**; stage `phase 8/8 seed`; rc=0.
- Phases (`run.log:3009-3020`): red_prepare **3057.8 s**, engine_template_build 673.9 s, golden_build 663.3 s, bootstrap_windows 140.5 s, snapshot 123.8 s, apply_team_boxes 62.6 s, create_engine 50.0 s, engine_from_template 28.5 s, wait_engine_ssh 16.4 s, push_event_conf 12.2 s, final nakon 8.5 s.
- Exit path (`run.log:3023,3029,3045`): `scrim-one-light is live` / `START HELD: the competition is NOT started` / `[dashboard] succeeded rc=0`.
- Estate at capture: 0 resources, `last_phase=8` (the range was destroyed at 19:04 by run-6772d700); log shows 6 team boxes, engine, 3 goldens and red01 built.
- The scrim evidence in this dir is **not this run's**: set `run-bb9b2f91`, `test.json.created_by` = run-3f98122a `run-agent-scrim.py` (worktree `.../run-3f98122a/engine`, rev 1fa29da), created 18:41:52 with `--skip-deploy --keep-range --duration-min 10`; verdict **FAILED RUN**, score 0, gates 7+/5-/0.
- Scrim numbers: red takedowns 6 (>=6 PASS), min_team 3, restore_reactions 0/>=3 FAIL, tactics 8, footholds 2, max_down 3 PASS; blue cycles_rc0 **1 vs >=2 FAIL** (1 cycle, cut by the event window), restorations 0, injects 0/1 FAIL, notebook 1/10 FAIL, timeouts 0; 2 explicit blue_restore events vs 0 restorations.
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-23/run-c70db885/` (MANIFEST.json); paths below are run-relative.

## What happened
The deploy built the engine template (11 min) and the three goldens (11 min) from scratch, then brought up all six team boxes, the scoring engine on 10.0.0.254 and red01 — held, not armed. Nearly two thirds of the wall clock went to phase 7 `red_prepare` (3057.8 s), while the range was explicitly "PREPARED, not armed". Thirty-eight minutes after the run ended, run-3f98122a attached a 10-minute scrim with `--skip-deploy`, published injects were still the 4 from deploy, and blue got exactly one cycle before the event window cut it. Red logged 6 takedowns and 2 windows footholds, but blue restored nothing the scoreboard counts and the interaction score was 0: the report calls it "parallel monologues". The range was torn down by run-6772d700 at 19:04, four minutes after the report was generated.

## Findings
- [tlaloc] Deploy is dominated by red seeding: `red_prepare` is 3057.8 s of the 4878 s (63%) even though `run.log:3003` says `tlaloc : range PREPARED, not armed (--hold-start)` — the time is spent before anyone can play (`run.log:3009`).
- [harness] The FAILED-RUN verdict sits in this deploy's workspace under the deploy's estate id, so the digest and any per-run reader attribute the 10-min scrim to this deploy; only `test.json.created_by.worktree .../run-3f98122a/engine` and the 18:41 creation time say otherwise (`comp/.automated-tests/run-bb9b2f91/test.json`).
- [gate] Restoration accounting contradicts itself in the same report: `restorations 0` and `down 22/25 min` (team1/team2) against `explicit blue_restore events: 2` (`INTERACTION.md` §Red/§Blue interaction).
- [harness] A 10-minute window against a 900 s cycle makes the blue gates unreachable: `cycles rc=0: 1 of 1 logged (... cut by the event window: 1)`, `notebook liveliness: 1` (`INTERACTION.md` §Blue) — run-3f98122a was launched with `--duration-min 10`.
- [comp:scrim-one-light] 4 injects were published at deploy and 0 submitted in the scrim; the injects layer is scored but unequalled by the window (`INTERACTION.md` "injects at capture: 4 published, 0 submissions").
- [dashboard] Even a "held" deploy prints every admin/scoring/inject/team/box credential in the banner (`run.log:3031-3040`); the dashboard log view is the only reader and nothing redacts it.

## Loose ends
- Whether the 10-minute scrim was meant to be a scored rehearsal or a smoke; its verdict is reported as the range's interaction result regardless.
- The final destroy (run-6772d700) passed no explicit `comp_dir`; it resolved the range workspace after the earlier moves.

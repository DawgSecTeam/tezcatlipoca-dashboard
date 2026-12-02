# Findings ledger (cross-run, from the batch summaries)

Running accumulation while the per-run summaries land. Evidence paths are as reported by the
summarizers; root is `/home/hna/tez-dashboard-data/runs/` unless written out in full.
Tags: `[tlaloc]` `[engine]` `[comp:<name>]` `[dashboard]` `[harness]` `[gate]`.

## Quantitative frame (computed, `analysis/scrim-metrics.json`, 87 evidence sets, 32 with verdicts)

| window | verdicts | red takedowns | red restore-reactions | blue cycles rc=0 | blue restorations |
|---|---|---|---|---|---|
| Nov 12–13 (long 90–190 min) | 2 GREEN, 2 NOT READY | 5–79 | 0, 64, 73 | 3–18 | 0–29 |
| Nov 16–19 (mixed 5–130 min) | 1 GREEN, 9 NOT READY, 2 FAILED, 1 NO INTERACTION | 4–40 | 0–34 | 0–7 | 0–17 |
| Nov 23–25 (short 8–40 min) | 8 NOT READY / NO INTERACTION / FAILED | 1–9 | **0–1** | **0–4** | 0–12 |

Only 3 of 32 scored scrims ever reached GREEN, all with ≥ 90-minute windows. Every run after
Nov 23 (windows ≤ 40 min) fails the interaction gates, and `restore_reactions` — the gate the
docs call "the tug-of-war itself" — has been ≈ 0 since Nov 16.

---

## A. tlaloc (the red agent)

1. **[tlaloc] clef's route to the LLM gateway has no valid key → red silently runs deterministic.**
   `clef HTTP 401 "LiteLLM Virtual Key expected. Received=****"` in decision notes while the
   main LLM probe returns 200; 33/33 decisions `source: deterministic` in one run, 79/146 below
   θ in another. — run-3f98122a `evidence/run-bb9b2f91/evidence/red/events.jsonl`;
   run-77f4d045 `evidence/run-4d9f2066-run2/…` (RED-TEAM.md CLEF section); run-fa766346
   `evidence/run-84c0e45d-run5/evidence/red/events.jsonl`
2. **[tlaloc] θ=0.60 gating mis-scales near-threshold answers into silent defaults.**
   `pressure_count top_prob 0.559 θ=0.60` → deterministic pick, 7/8 cycles.
   — run-5662fa6d `evidence/run-4d86028c-run6/evidence/red/events.jsonl`;
   run-4158775c RED-TEAM.md:73-156 (`max action p_yes 0.07 … deterministic pick`)
3. **[tlaloc] The deterministic picker re-picks a refused/blocked action forever (dead loop).**
   `rotate_credlist` re-executed on the same target/user for cycles 4–10 *after* the
   "already failed twice — inspect the box instead" precondition; same loop for cycles 2–8 on
   another rev; recurs 2.5 h apart on one range → planner defect, not a flake. This is what the
   `stalls` gate then mis-scores as 0 stalls.
   — run-9add3df5 `evidence/red/tlaloc-journal.log`; run-ba0da6a0 `INTERACTION.md §Red`
   (stalls=2); run-75f845e6 `evidence/run-79d9e5cd-run3/RED-TEAM.md` cycle 8;
   run-deddca27 `evidence/red/events.jsonl` cycles 3–10
4. **[tlaloc] …and the mirror defect: `rotate_credlist` succeeded 5× on the same account with no
   cooldown.** No dedupe/once-per-target memory in either direction.
   — run-4158775c `evidence/…/report.md` cycle log
5. **[tlaloc] `lockout` self-disables red and disables blue — it takes SSH down through
   credentials while the "SSH is never a target" rule keeps it off the takedown counter.**
   run-deddca27: after locking Administrator on win02, red's own ssh resets and the next 7
   cycles are failed retries. run-f6176a71 (a3bb47bc): **both teams 0 up / 5 down including the
   SSH pins**, score 1, blue could not recover. run-4158775c: `web01-ssh` flapped DOWN/UP/DOWN
   via rotate_credlist on the scorer's own pin user while takedowns stayed 1.
   — `evidence/red/events.jsonl`, `INTERACTION.md §Final scores`, `monitor.log` T+4..6
6. **[tlaloc] blue_restore detector manufactures restores that the scoreboard contradicts.**
   Restores credited to blue while the pin is down continuously from kill to capture; also the
   inverse (red saw 5–7 restores, scorer counted 0–1). Mis-steers `priority_team`.
   — run-3f98122a events.jsonl 23:52:06/23:53:12Z; run-4da59d5b T+3 `2:db01-sql`;
   run-ba0da6a0 `BLUE-TEAM.md:21`; run-5e371966 + run-75b417ef `INTERACTION.md §Blue interaction`
   vs `§Blue`; run-deddca27 `evidence/red/tlaloc-journal.log:31-32` ("restores: 33 / blue_restores: 4")
7. **[tlaloc] Stale state survives across attempts.** Report cycle timestamps ~3.5 h *before*
   this run's T0; journal says `footholds 8 / seed_boxes 8` while the seed manifest proves 1 box
   planted. `/var/lib/tlaloc` is never reset between attempts on a `--keep-range` range.
   — run-fa766346 `evidence/red/report.md`, `tlaloc-journal.log`, run.log:~160
8. **[tlaloc] `stop_rename_config` sets Windows start-type 4 (disabled), so even the auto-restore
   watchdog cannot heal it**; blue had to root-cause it by hand.
   — run-a745a946 `BLUE-TEAM.md §LOG.md 19:06`
9. **[tlaloc] Long-command ceiling breaks persistence/restores.** `persist timestomp` fails on
   Windows `rc=1: The command line is too long`; the win02 implant_channel restore command is a
   single ~30-clause one-liner — one length failure from leaving implants in a `--keep-range`
   range.
   — run-9add3df5 `evidence/red/events.jsonl`; run-ba0da6a0 `RED-TEAM.md §Restore table`
10. **[tlaloc] Mechanical noise at exit**: benign paramiko `AttributeError: 'NoneType' object has
    no attribute 'time'` in `BufferedFile.__del__` in 3 of 4 journals + repeated
    `Socket exception: Connection reset by peer (104)`.
    — `evidence/red/tlaloc-journal.log` (run-5662fa6d, run-75b417ef, run-3f98122a)
11. **[tlaloc] Unit restarted mid-event** (2 `run_start` records inside a 10.8-min window) with
    the worst action-error rate in the set (39 ok / 7 failed).
    — run-75b417ef `events.jsonl`, `report.md`
12. **[tlaloc, positive] The loop does work when given room**: GREEN run-4c4a9507-run2 (score 14)
    — but with duplicate re-kills inside a minute (postfix T+34+T+35, dovecot T+37+T+38) that
    inflate `restore_reactions`. — `evidence/run-4c4a9507-run2/INTERACTION.md §Red`

## B. Engine / scrim harness

13. **[harness] `--cycle-timeout` on the CLI is ignored** — every log prints
    `TEZ_CYCLE_TIMEOUT=1500s` while launched with `--cycle-timeout 900`.
    — run-deddca27 run.log:2 vs :246; run-f6176a71 run.log:2 vs :220; run-3f98122a, run-4da59d5b
14. **[harness/gate] Short windows make the blue gates unreachable by construction**: 8–12 min
    events against a 900–1500 s per-cycle budget ⇒ ≥2 `cycles_rc0` cannot happen; pacing also
    pins an 8-min event in `phase: endgame` at minute 0 (cap 6 simultaneous down).
    — run-77f4d045 run.log:2 + `INTERACTION.md:37` + `run.json` pacing
15. **[gate] Blue accounting does not compose**: `cycles rc=0: 0 of 0 logged` (zero denominator)
    while the same line reports 4 cap-timeouts + 2 window-cuts, and `timeouts 0 PASS` while blue
    was verifiably working.
    — run-fa766346, run-5662fa6d, run-4da59d5b `INTERACTION.md §Blue`
16. **[harness] First scoreboard snapshot always fails to parse** —
    `JSONDecodeError: Extra data: line 1 column 5` in `monitor.log` T+0, and the failure is
    injected into blue's first prompt.
    — run-3f98122a, run-4158775c `monitor.log`
17. **[harness] Red state pull raises `run_tree() got an unexpected keyword argument
    'capture_output'`** (twice) yet a pull still lands. — run-fa766346 run.log:1782,1793
18. **[harness] Evidence collection silently under-reports**: `absent=14` artifacts on a run whose
    reports all exist; a red report "recorded as absent" then filed 63 s later;
    `sealed=0` / `writeup: needs-writeup` everywhere.
    — run-fa766346 run.log:1783 + `collection.json`; run-be6e9f6f-style ordering bug in
    run-f5d82929 run.log:797 vs :838
19. **[harness] Trail-wipe (clean_trails) defects**: one box "NOT cleaned" with a garbled line and
    no failure, and the phase ran **twice** back-to-back in another run.
    — run-f6176a71 run.log:193; run-f9b164a8 run.log:185-225
20. **[harness] Scorer vs watchdog disagreement on Windows services**: watchdog restores leave the
    scorer's pin DOWN, producing fake "blue restores" and unkillable-but-down services.
    — run-ba0da6a0 `BLUE-TEAM.md:21`; run-77f4d045
21. **[gate] Unbooked SSH outages** appear on final scoreboards with no red takedown recorded
    (`db01-ssh`, `web01-ssh DOWN since T+4`) — poisons down-minutes and the never-target-SSH rule.
    — run-ba0da6a0 `INTERACTION.md §Final scores`; run-75f845e6 `report.md` cycle-8
22. **[harness] Event-log self-contradiction**: "199 red events" vs 340 lines in `events.jsonl`.
    — run-fa766346
23. **[harness] Injects contradiction**: `injects: 0` (FAIL gate) vs "1 published, 2 submissions"
    in the same file. — run-fa766346 `INTERACTION.md §Final scores`
24. **[engine] Pressure rotation is degenerate on multi-team ranges**: 33/40 takedowns hit two
    boxes of one team (42% on one target) while the gate credits 21 restorations; a
    watchdog/red treadmill re-killed team2's db01 every ~70 s for 12 min.
    — run-fa766346 run.log 01:19-01:30, `INTERACTION.md §Red`
25. **[engine] `min_team_takedowns` gate row missing on older revs** (absent at ca48490 /
    3216149, present later) — the balance check the gate doc introduced after run-84c0e45d.
    — run-a745a946 `INTERACTION.md §Gates`; run-4da59d5b
26. **[engine] Pre-T0 verify `pins_registered` / `misconfig` / `injects` FAILs are routinely waved
    through as "interim"** and the event still starts.
    — run-75b417ef / run-5662fa6d / run-5e371966 run.log L23-38

## C. Competitions

27. **[comp:scrim-one-light, splunk-scenario, snap-trial-c2] Blue's Windows/SSH route is broken
    during scrims**: 0-byte cycle logs for a whole team, `Connection closed by UNKNOWN port 65535`
    repeated in `last-timeout.partial.log`. Two runs had a team that contributed literally
    nothing because its agent never got a shell.
    — run-5662fa6d + run-75b417ef team2 `blue-team*/cycles/`; run-5e371966
28. **[comp:*] Every scrim in the set ran `--skip-deploy --keep-range` on another run's range**,
    several with a second range live on the same Proxmox node; the dashboard's `has_comp:false`
    hides that coupling, so a teardown of one range can act on another's VMs.
    — run-3f98122a/4158775c/4b0989f2/4da59d5b batch report (parents run-c70db885, run-83cdabc5,
    run-b3a3cb12, run-4e8b3eca); run-fa766346 adopted a *crashed* deploy's range
29. **[comp:cde-2026 / sliver-practice-4box] Cross-attempt state adoption**: "adopted live — 465
    rows, no re-plant" after the parent deploy failed at "6/8 catalog-carrying boxes"; blue then
    finds implants/accounts dated to the deploy window. — run-fa766346 run.log:~160,
    `blue-team1/NOTEBOOK.md INC-1`

## D. Dashboard

30. **[dashboard] A scrim that scored 0 is recorded `succeeded rc=0`** — the verdict lives only in
    `evidence/run-*/test.json`, so the board, `/api/runs` and any MCP poller see success. This is
    the single most repeated finding across batches (agent-3: "every run's exit path ends
    `[dashboard] succeeded rc=0`").
31. **[dashboard] Plaintext credentials in `run.log`** (deploy banner: admin/scoring/inject
    logins) — run-f6176a71 run.log:6-9. Contradicts the diagnosis layer's redaction promise.

## E. Archive/ops state observed while inventorying

32. One range (`run-84f36292`, scrim-one-light, deployed Nov 23) is flagged `live` with 14 estate
    resources; its engine IP is unreachable and every VM it records is **stopped** on the node —
    the estate document, not reality, is what keeps it on the board.
33. 246 of 247 run dirs (27 GB) are eligible for archive; the Proxmox cluster carries 208 VMs,
    the overwhelming majority stopped, from abandoned attempts (templates/goldens named
    `engine-template`/`golden-*` repeated across vmid blocks).

---

# Additions from batch A5 (CDE-2026 long runs + smokes)

34. **[engine] An uncaught `CycleTimeout` in `scrim/red_c3rberus.py:189` (`red_feed_loop`) killed
    the red-operator thread at T+92 and flipped a verdict-GREEN run to rc=1 FAILED.** A run that
    passed 11/11 gates is reported as a failure by the harness; its 6 operator cycles had already
    returned rc=1 for the whole event. — run-c1cabbd9 `evidence/run-9b5c556a-run2/run.log:1702-1735`,
    `:294+`
35. **[engine] `run_tree() got an unexpected keyword argument 'capture_output'`** breaks the red
    state pull at two different revs (aa425b4, e8eecb7) — confirms finding 17 is not a one-rev
    regression. — run-c1cabbd9 run.log:2207,2224; run-be6e9f6f run.log:1770,1781
36. **[tlaloc] Red report aggregation is wrong on re-attempts**: "Impacts recorded: 0 / Blue
    restores seen: 0 / event clock 759.0 min" for a 120-min run that logged 69 takedowns.
    — run-c1cabbd9 `evidence/run-9b5c556a-run2/RED-TEAM.md` head
37. **[tlaloc] Two clef questions never pass θ**: all 31 `low_confidence` events are
    `pressure_count` (p 0.30–0.54 vs θ=0.60) and `escalate_now` answers "no" at p≈0.83–0.88, so
    escalation is structurally unreachable. — run-be6e9f6f `evidence/red/events.jsonl`,
    `report.md` cycles 27-30
38. **[tlaloc] `events.jsonl` / journal carry over across attempts of one range** (run2 contains
    run1's `run_start` and 02:19Z plants; 3 T0 actions fail on a stale "no live callback") — the
    cross-attempt-state defect of finding 7 in a second form. — run-be6e9f6f
    `evidence/red/events.jsonl`, `tlaloc-journal.log:1-5`
39. **[harness/gate] The watchdog, not blue, is generating most of blue's "restorations"**: 30
    db01 watchdog restores vs 24 restorations credited to blue, and those fake restores are what
    fuel red's `restore_reactions`. The interaction score is partly red-vs-harness.
    — run-be6e9f6f `watchdog.log`, `INTERACTION.md` (sharpens findings 6 and 20)
40. **[harness] A timed-out cycle leaves no per-cycle log** — only an overwritten
    `last-timeout.partial.log`, so the 4×1200 s cap burn that failed the one red-flag gate is
    un-auditable. — run-be6e9f6f `blue-team1/cycles/`, `INTERACTION.md §Gates` (extends 15)
41. **[harness] Neither blue agent ever writes its own REPORT.md**, even after 6–8 rc=0 cycles —
    100% of blue after-actions in this estate are harness-synthesized.
    — run-be6e9f6f `BLUE-TEAM.md:1-3`, `blue-team2/REPORT.md:1-3`
42. **[engine] A `--keep-range` range re-enters scrim with scoring PAUSED**, so the first pre-T0
    verify fails on every pin until a fire test incidentally unpauses it — the routine "interim"
    waiver of finding 26 has a cause. — run-c64b61fa run.log:23 vs :39; run-d9fcfb56 run.log:25 vs :41
43. **[tlaloc] `lockout`/`rotate_credlist` take SSH down with 14 ok actions and 7 reported impacts
    but 1 scored takedown** — the reporting/counter gap of finding 5 measured from red's own side.
    — run-d9fcfb56 `INTERACTION.md §Final scores`, `RED-TEAM.md §Pressure`
44. **[gate] An 8-minute smoke run (`FAILED RUN`, score 0) and a GREEN 120-minute run of the same
    competition differ only in window length** — confirms the threshold set is window-blind
    (finding 14). — run-c64b61fa vs run-c1cabbd9

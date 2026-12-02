# run-f9b164a8 — splunk-scenario / scrim (succeeded, rc=0, 2026-11-24 11:30 EST)

**One line:** 8-minute single-team scrim on a prepared splunk range (`--skip-deploy --keep-range`, workspace of run-7ca90c31); red worked, blue never completed a cycle — verdict **FAILED RUN**, score 0, "parallel monologues", while the dashboard still logged succeeded rc=0.

## Facts
- engine `origin/prep-snapshot @ 5142f20` (run.log:1); proxmox `https://10.0.0.150:8006`; engine 10.0.0.253, red01 10.0.0.246 (vmid 3550), team1 subnet 160; boxes splunk01/win01/web01; both agents `k2-horizon-7b` @ `http://10.0.0.143:8082/v1`, `--cycle-timeout 900` but announced `TEZ_CYCLE_TIMEOUT=1500s`-style pacing (same flag/announcement mismatch as run-deddca27).
- Phases (test.json): verify 11:32:43 (interim FAIL, continuing, run.log:45), telemetry ensure with red stopped 11:30:33→11:32:43 (2 min, run.log:11/17), blues 11:34:50, T0 11:37:08, capture 11:44:56. Seed 3/3; 5 injects pre-published + re-anchored at T0; plant integrity 9/9 after wipe.
- Verdict FAILED RUN score 0 (restorations 0, restore-reactions 0, evictions 0, injects 0, eradication 0), 6 gates pass / 6 fail. Red: takedowns 3 (<5 FAIL), restore_reactions 0 FAIL, but tactics 9, initial access spray 1, **actions 25 ok / 0 failed**, stalls 0. Blue: cycles rc=0 **0** (1 window-cut, 0 cap-timeouts), restorations 0, injects 0/≥1, notebook 0/≥10.
- Evidence dir 28 MB (32 M by `du`); deep tree not walked per lead steer.

## Exit path
```
[11:44:56] blue-team1 cycle T+0 TIMED OUT at the event window
[11:45:21] artifacts collected: absent=11, failed=0, files=32, ok=21
[11:45:21] --keep-range: leaving the competition range up (red01 and its segment kept)
[dashboard] succeeded rc=0
```

## What happened
Red seeded all three boxes, then executed 25 clean actions in 8 minutes — 3 takedowns plus persistence/rotation noise — and its sensors saw blue restore splunk01-splunk at T+1 and win01-winrm at T+2 (winrm went back DOWN by capture; splunk ended UP). But blue's only cycle was still running when the window closed: no LOG line, no NOTEBOOK entry, no submission, no completed rc=0 cycle, so the interaction score is 0 by construction even though two restores physically happened. An 8-min scrim cannot produce ≥2 completed blue cycles at this model's cycle cost; the window cut the whole blue side.

## Findings
- [harness] two restores observed by red vs restorations 0 and cycles "0 of 0 logged" vs BLUE-TEAM.md "Cycles (1 recorded)" — blue activity that happened is invisible to the score when the cycle dies mid-window (INTERACTION.md §Blue interaction vs §Blue; BLUE-TEAM.md §Cycles).
- [harness] trail wipe ran **twice** back-to-back (11:36:43–52 and 11:36:59–11:37:08, run.log:185–225), burning ~25 s of pre-T0 and re-touching all 3 boxes — the director-start step re-triggered the wipe path.
- [tlaloc] red behaved well when healthy: 25/25 actions ok, 9 tactics, spray_access initial access logged — the zero here is blue's, not red's (INTERACTION.md §Red; RED-TEAM.md Pressure: impacts 8).
- [tlaloc] takedown label `Enable WinRM (stop_rename_config)` on win01 (INTERACTION.md §Red) — red "takes down" a service named after an enable action; the pin `win01-winrm` then oscillated (red seen restore T+2, still DOWN at capture) with no red restore-reaction credited.
- [engine] 8-min `--duration-min` with ~6–15 min blue cycles: gate `cycles_rc0 >= 2` was unachievable at launch; the pacing banner even printed "TEZ_CYCLE_TIMEOUT=1500s over 8 min" semantics — window should be validated against cycle cost at start (run.log:2, INTERACTION.md gates table).
- [dashboard] `FAILED RUN` verdict recorded as run state "succeeded rc=0" — correct per design (rc is the driver's) but the queue's success badge reads healthy for a score-0 run; contrast run-f6176a71 had the same shape.
- [comp:splunk-scenario] 5 injects published, window opened inside the run, 0 submissions — nothing was collected; and splunk01-ingest/splunk01-ssh pins DOWN since T+4/T+6 were never in red's takedown list (block_port/lockout side effects, INTERACTION.md §Red).

## Loose ends
- splunk01-ssh DOWN is not attributable from INTERACTION alone (red's lockout vs its own hardening) — events.jsonl sampling skipped per lead steer.
- Whether blue's restores came from the blue-watchdog (LOG never says) or the in-flight agent; blue-team1/cycles/last-timeout.partial.log would show, unread per steer.

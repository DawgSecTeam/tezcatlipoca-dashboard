# run-deddca27 — scrim-one-light / scrim (succeeded, rc=0, 2026-11-17 04:32 EDT)

**One line:** 10-min two-team scrim on an already-deployed range (`--skip-deploy --keep-range`, workspace of run-4b30bf22); red killed fast then self-disabled; verdict NOT READY (score 4, 7 pass / 4 fail gates) despite dashboard "succeeded".

## Facts
- engine `origin/prep-snapshot @ 9389710` (run.log:1); endpoint `https://10.0.0.150:8006` node `proxmox`; engine IP 10.0.0.254; teams 152/153, boxes win02/web01/db01; red+blue model `k2-horizon-7b` @ `http://10.0.0.143:8082/v1` (shared lock; test.json:17).
- Phases (test.json:78–109): verify 04:32:25 (interim FAIL: pins_registered, misconfig, injects — run.log:23–37; authoritative pre-T0 verify PASS run.log:207) → blues+red staged 04:34:34 → T0 04:36:38 → capture/teardown 04:46:38. Seed 6/6 boxes pre-T0 (run.log:172); 4 injects re-anchored at T0.
- CLI said `--cycle-timeout 900` but launch line announced `TEZ_CYCLE_TIMEOUT=1500s` (run.log:2 vs :246).
- Verdict NOT READY, score 4 = restorations 1 + red restore-reactions 2 + injects 0 + eradication 1 (INTERACTION.md:9). Gates: red takedowns 6/6 PASS, restore_reactions 2/≥3 FAIL, tactics 5 PASS, win footholds 2 PASS, max-sim-down 3 PASS, stalls 0 PASS; blue cycles_rc0 2 PASS, restorations 1/≥2 FAIL, injects 0/≥1 FAIL, notebook 8/≥10 FAIL, timeouts 0 PASS.

## Exit path
```
[04:47:15] artifacts collected: absent=15, failed=0, files=44, ok=29
[04:47:15] evidence flush: 175 file(s) -> .../runs/run-deddca27/evidence/run-08401dde-run7
[dashboard] succeeded rc=0
```

## What happened
Red (cycle cadence ~60 s) swept 6 takedowns in cycles 1–2 (09:36:39–09:37:50, events-T+NNN snapshots under evidence/red/) + 2 block_ports, then a lockout on team1 win02 (09:39:01) that killed its own Administrator access: cycles 4–10 all `rotate_credlist` failures — first TransportError "Connection reset by peer" on .152.3, then "lead does not exist" on .153.3 — 7 of 10 cycles wasted, zero new pressure (but under the 10-min stall threshold, so stalls=0). Blue ran 1 cycle each (shared endpoint serialized team2 to start at T+5); team1's single restore attempt failed on a sudo password pipe; team2 restored web01-http. tlaloc's own end-of-run stats claim "restores": 33 with blue_restores 4 (journal 09:47:06 block), inconsistent with everything else.

## Findings
- [tlaloc] lockout self-disabled red: after `lockout` on 192.168.152.3 Administrator, red's own ssh to that box resets (events-T+004..006 rotate_credlist TransportErrors); lockout should invalidate/downgrade that box's access path in world.json — evidence/red/events.jsonl cycles 3–7.
- [tlaloc] cycles 4–10 burned entirely on failing rotate_credlist (7 consecutive failures incl. 2 after the "failed twice — inspect instead of re-running" precondition told it to inspect; it kept proposing the same action) — evidence/red/events.jsonl decision_result cycle 6/7/10.
- [tlaloc] stall gate passed (0 stalls) while red was effectively dead for the last 7 minutes — a run with 70% no-impact cycles reads "healthy" to the gate; INTERACTION.md:26.
- [tlaloc] "restores: 33" in tlaloc's own journal stats vs 4 blue_restores vs 1 scoreboard restoration — evidence/red/tlaloc-journal.log:31; tlaloc counts health-check re-up polls as restores.
- [tlaloc] low_confidence gate fired once during the pre-T0 director run (pressure_count top_prob 0.304 < θ 0.6) then director was stopped for the fire test — evidence/red/events.jsonl 09:31:11 + run.log:10.
- [engine] cycle-timeout mismatch: CLI `--cycle-timeout 900` vs printed `TEZ_CYCLE_TIMEOUT=1500s` (run.log:2 vs :246).
- [engine] pre-T0 seed traffic (spray/persist 09:28–09:31) is written into the same events.jsonl the scorer consumes, and tlaloc ran a full director cycle pre-fire-test producing decision/executed noise in the event stream — evidence/red/events.jsonl run_start 09:28:24 vs 09:36:35.
- [harness] scoreboard (monitor.log) shows team1 web01/db01/win02 DOWN from T+2 to end; team2 web01 restored at T+9 only — INTERACTION per-team "down 22 min/20 min" matches the 10-min window doubled (per-service minutes), easy to misread.
- [harness] BLUE-TEAM.md says "Cycles (1 recorded)" for team1 while INTERACTION counts cycles_rc0=2 "of 2 logged" — two different cycle tallies in the same dir (BLUE-TEAM.md §Cycles vs INTERACTION.md:40).
- [comp:scrim-one-light] team1's one-change restore failed: `echo $BOX_PW | sudo -S …` through mybox → "Sorry, try again / no password was provided" while team2's plain `sudo`-free `systemctl` path worked — blue-team1/cycles/cycle-T+000.output.log (last commands) vs blue-team2/cycles/cycle-T+005.output.log:5. Password-pipe quoting through the jump is a usability trap for blue agents.
- [tlaloc] paramiko teardown crash: "Exception ignored… AttributeError 'NoneType' object has no attribute 'time'" at process exit — evidence/red/tlaloc-journal.log:40–47. Cosmetic but poisons journal scans.

## Loose ends
- restore_reactions=2 source unclear: no re-kill appears in events.jsonl; likely the 2 block_port actions following the 09:37:48 blue_restores poll — check scrim_report derivation.
- interim verify FAIL (pins misconfig injects) on the `--skip-deploy` prepared range then PASS 4 min later: whether staging fixed the range or the interim verify ran against stale state, this run alone can't say.

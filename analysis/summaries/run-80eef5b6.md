# run-80eef5b6 — splunk-scenario / destroy (succeeded, rc=0, 2026-11-24 11:45)

**One line:** The teardown of the third `FAILED RUN` splunk-scenario scrim: verdict recorded (score 0, 6 pass / 6 fail), red captured, 9 resources down, and another range's 1721 skipped.

## Facts
- engine `prep-snapshot @ 5142f20`; run.log 4 KB.
- `Verdict: FAILED RUN — interaction score 0 (6 pass / 6 fail / 0 n/a)`; archived to `~/.tezcatlipoca/automated-tests/comp/run-4d9f2066-run3`.
- `red01: capturing tlaloc's verdict on 10.0.0.246` → stopped → destroyed (vmid 3550).
- Tag guard: skipped `team1-web01 1721` (`comp-scrim-one-light;run-166a1729`); pre-stopped its own 1800/1801/1802.
- Destroyed 9 incl. 3 boxes, 3 goldens, engine, engine_template; `[estate] ok`.

## What happened
The third splunk-scenario attempt (10:46, 11:05, 11:30) each scored `FAILED RUN · 0` with an identical gate table, torn down within 75 minutes. The verdict is only in this destroy's banner.

## Findings
- [dashboard] The `FAILED RUN` verdict is recorded in the **destroy's** log, not in either run's record — an operator who reads the scrim run page sees `succeeded` (ledger finding 30, now confirmed a fourth time).
- [engine] Three identical attempts, three identical verdicts, 44 minutes end to end: this is the clearest evidence in the estate that re-running a short scrim does not change its outcome (window-blind gates, ledger finding 14/44).
- [engine] The vmid-block overlap (scrim-one-light 1721 inside splunk-scenario's box set) recurs a fourth time.

## Loose ends
Whether any of the three attempts differed in configuration (blue model, window) — three identical results suggest not.

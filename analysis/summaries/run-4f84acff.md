# run-4f84acff — cde-2026 / resume_deploy (succeeded, rc=0, 2026-11-17 20:12)

**One line:** A successful CDE-2026 resume that reached "live" and printed the full admin/scoring/team credential set into `run.log`.

## Facts
- engine `main @ 7eb3231`; run.log 9 KB.
- Phase timings: `[2] create_engine 65.1s`, `[2] wait_engine_ssh 47.9s`, `[predomain] nakon 22.3s`, `[4] prep_apt 21.6s`, `[4] wait_boxes_ssh 12.5s`.
- Banner: `CDE-2026 is live`, `Scoreboard http://10.0.0.251`, admin/scoring/inject logins, team1/team2 logins with subnets, `Box login: blueteam / …`, credlist.
- `[dashboard] succeeded rc=0`.

## What happened
The resume completed every remaining phase and brought the range up. As with run-3ae49703, success is accompanied by a credentials dump into the operator log.

## Findings
- [dashboard] **Second confirmed plaintext credential leak into `run.log`** (run-3ae49703 is the first; ledger finding 31) — this is the deploy driver's success banner, so it fires on every successful CDE-2026 deploy/resume.
- [engine] Phase cost data shows `create_engine` + `wait_engine_ssh` = 113 s of the run; the wait is 42 % of engine creation, worth a readiness shortcut.
- [engine] The banner says `Saved to: competitions/CDE-2026/`, a path that does not exist for this run (it deployed from `run-4f8dce5f/comp`) — reproducible path drift.

## Loose ends
Whether `credentials.txt` written next to the workspace is inside the evidence tree the dashboard serves.

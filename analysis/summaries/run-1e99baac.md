# run-1e99baac — cde-2026 / scrim (failed, rc=1, 2026-11-16 22:18)

**One line:** A 90-minute `--skip-deploy` scrim of cde-2026 killed at the pre-T0 fire test: the
team1 web01 http unit came back up (`http=200`) but the scoreboard never returned a readable
payload, so down/restored/healed could not be proven and the harness refused to start the event.

## Facts
- engine `origin/main` @ `7223b6755c42` (`analysis/digests/run-1e99baac.md:3`); log
  `/home/hna/tez-dashboard-data/runs/run-1e99baac/run.log` (8 KB; no comp copy, no evidence tree).
- cmd: `run-agent-scrim.py --competition cde-2026 --comp-dir .../run-425e6b8d/comp --teams 2
  --duration-min 90 --red-model qwen3.8-flash-next --blue-model qwen3.8-flash-next --blue-watchdog
  --skip-deploy --cycle-timeout 1200 --scoring-vmid 1278 --team-identifiers 127,128
  --engine-mgmt-ip 10.0.0.251 --keep-templates` (run.log:2). Harness run dir
  `…/run-425e6b8d/comp/.automated-tests/run-84c0e45d` (run.log:3).
- Range: engine 10.0.0.251, nets 127/128, 8 machines; templates `engine 0d7b38877b48 | golden
  {ad01 d9b789673938, ftp01 369f05f2fe8b, web01 0982ac97e4a9, db01 a82bce70fa8d}` (run.log:8,35).
- Window 22:19:01 → 22:33:36 ≈ 14 m 35 s, all of it consumed by fire-test polling
  (`dashboard.log` started/failed; ssh probe cadence ~30 s, run.log:44-77).
- Verdict/gates: **none produced** — aborted in `fire_test.stage_verify`
  (`scrim/cli.py:209 → fire_test.py:100 → :235`, run.log:84-93) before red staging, so no
  `test.json`/`INTERACTION.md` for this attempt.
- Exit path: `fire test: down_detected=None restored=False healed=False` then
  `fire test failed — team1 web01-http was not verifiably down and restored, so the scoring path
  is unproven.` (run.log:79,94).

## What happened
Interim verify showed a healthy range with two red gates — `pins_registered : FAIL` (9 pins missing,
expected with a paused loop) and `injects : FAIL` — plus an AD member-SID share note (run.log:14).
The fire test unpaused a scoring loop "left PAUSED by the previous teardown" (run.log:39), picked
`httpd on 192.168.127.4 (port 80)`, stopped it, and then spent 6 minutes waiting for the scoreboard
to *report* the outage: every read returned `ValueError: unexpected payload: None`
(run.log:56,66,72,78) while the box itself answered `http=000` when down and `http=200` after
restore. Three restore attempts, same unreadable scoreboard → `down_detected=None` (not False:
unknown), and the harness refused to open the event. 38 seconds earlier, a resume_deploy of the
same competition from a different workspace had succeeded rc=0 (`run-3ae49703`, 22:18:23,
`dashboard.log`).

## Findings
- [external service] The Quotient scoring engine's scoreboard API returns an empty/None payload
  that the harness parses as `ValueError: unexpected payload: None` for 14 minutes (run.log:56,66,
  72,78). The box-level signal (`web01 http=200`) proves the range was fine; only the scoring
  telemetry path was broken. This is the owner of the failure.
- [harness] The fire test distinguishes "not restored" from "cannot read the scoreboard" in its
  data model (`down_detected=None`, run.log:79) but collapses both into one RuntimeError whose
  manual-fix text tells the operator to restart **httpd on web01** (run.log:94) — pointing the
  repair at the wrong machine. Evidence: run.log:79 vs run.log:94.
- [harness] 14 minutes of ~30 s polls produced no scoreboard diagnostic (no HTTP status, no body
  excerpt) — a status line per attempt would have made this self-explanatory.
  Evidence: run.log:56-79.
- [engine] `scoring loop was PAUSED (left by the previous teardown) — unpaused (HTTP 200)`
  (run.log:39): the scrim is silently repairing prior-run state again, exactly as in
  run-1e6a775e run.log:39. Two runs on two competitions needing the same unpause repair says the
  teardown leaves the loop paused and the next run cannot tell paused from broken.
- [dashboard] Infra left behind: `--skip-deploy --keep-templates` + abort before T0 means the full
  cde-2026 range stayed up; no auto-reclaim for this run (`grep run-1e99baac dashboard.log` = 3
  lines). Also left the **red director stopped** for the fire test, which is only "restarted after
  the seed" (run.log:10) — and the seed never ran.
- [dashboard] Co-tenancy warning named two other live ranges on the node, incl.
  `run-08401dde: 8 guest(s)` — the still-live range of my run-1e6a775e, failed 4½ h earlier
  (run.log:7).
- [comp:cde-2026] `injects : FAIL` here and in run-1e6a775e (different competition) — see that
  file's finding; this run confirms the gate is failing estate-wide, not per-comp.

## Loose ends
- Whether the scoreboard was down, still indexing after the unpause, or returning a schema the
  harness can't parse; the `.automated-tests/run-84c0e45d` tree (another run dir) with
  `scoreboard-state.jsonl` would settle it, per `docs/rehearsal-gates.md` §gate caveats.
- Whether `--blue-watchdog` or `--cycle-timeout 1200` mattered at all: nothing got that far.

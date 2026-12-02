# run-1e6a775e — scrim-one-light / scrim (failed, rc=1, 2026-11-16 17:47)

**One line:** A `--skip-deploy --keep-range` scrim that never reached T0: staging finished, red
reachability passed, and the authoritative pre-T0 verify refused the event on one gate —
`injects : FAIL`.

## Facts
- engine `origin/prep-snapshot` @ `efefb47afe88` (`analysis/digests/run-1e6a775e.md:3`); log
  `/home/hna/tez-dashboard-data/runs/run-1e6a775e/run.log` (19 KB, mostly urllib3 TLS warnings;
  no comp copy, no evidence tree in this dir).
- cmd: `run-agent-scrim.py --competition scrim-one-light --comp-dir .../run-4b30bf22/comp
  --teams 2 --duration-min 30 --red-model k2-horizon-7b --blue-model k2-horizon-7b
  --llm-base-url http://10.0.0.143:8082/v1 --keep-range --skip-deploy --cycle-timeout 900`
  (run.log:2). Harness run dir: `…/run-4b30bf22/comp/.automated-tests/run-08401dde` (run.log:3).
- Range: engine 10.0.0.254, team nets 152/153, red01 vmid 3460 @ 10.0.0.245, 6 machines
  (win02/web01/db01 ×2). Templates `engine 0d7b38877b48 | golden {win02 4c96dbe89d43,
  web01 437f3ecfe91b, db01 54e742bc3791}` (run.log:8,35).
- Window 17:47:25 → 17:51:46 ≈ 4 m 21 s (`dashboard.log`); no T0, no cycles, **no verdict and no
  gate table were ever produced** — the run aborted inside `red_stage.stage_red`.
- Exit path (`scrim/cli.py:213 → red_stage.py:249 → :91`, run.log:168-178):
  `pre-T0 verify refused the event: gating FAILs: injects : FAIL (verify rc=1). Fix the range, or
  name acceptable failures with --allow-gate-fail telemetry,injects — not an event to start.`

## What happened
Pre-staging verify at 17:47:29 was already red on two gates — `pins_registered : FAIL missing:
db01-sql, db01-ssh, web01-http, web01-ssh, win02-ftp` and `injects : FAIL` (run.log:23,29) — but
that verify is explicitly interim, and the fire test then passed cleanly
(`down_detected=True restored=True healed=True`, run.log:51), which also cleared the 5 pins
(`pins_registered : PASS 5 pinned checks`, run.log:147). Blue kits were staged for both teams, the
red LLM tunnel came up, and tlaloc seeded 6/6 boxes before T0. The authoritative verify repeated
every gate green except `injects`, and `verify_red_reaches_teams` treated a gating FAIL as a hard
refusal, so no event started.

## Findings
- [harness] The pre-T0 refusal is correct and cheap: it aborts in 4 minutes instead of paying a
  30-minute window for a `NO INTERACTION` run. Evidence: run.log:178 + gate list run.log:145-161.
- [engine] `injects` fails with **no reason string at all** (`injects : FAIL`, run.log:29,155)
  while every other gate prints an explanation. The one gate the harness names as the
  interaction-score contributor is the least diagnosable one. Evidence: run.log:29,155;
  `tezcatlipoca-engine/docs/rehearsal-gates.md` §"The one-line rule".
- [comp:scrim-one-light] `--skip-deploy` ran on a range whose injects had never been (re)planted:
  the same range's earlier state had `injects` FAIL at the interim verify too (run.log:29), i.e.
  the defect predates this run. Cross-ref run-26e6217e / run-20c1ddc1 (redeploys of this same
  workspace `run-4e8b3eca/comp`, tags `run-c5625d98`) — different workspace, same competition.
- [engine] `pins_registered` was FAIL purely because the scoring loop was **paused, left by the
  previous teardown** (run.log:23 + run.log:39, which unpaused it → PASS). A pause state from an
  earlier run masquerading as 5 missing pins is a misleading first impression; the fire test's
  unpause is doing silent repair work. Evidence: run.log:39.
- [dashboard] Infra left behind, by design (`--keep-range`) and by the abort point: the range was
  still live 4½ h later and is named in run-1e99baac's own warning as `run-08401dde: 8 guest(s)`
  (`/home/hna/tez-dashboard-data/runs/run-1e99baac/run.log:7`). No auto-reclaim line exists for
  this run (`grep run-1e6a775e dashboard.log`).
- [engine] Launch-time co-tenancy warning fired: "another tezcatlipoca range is RUNNING on proxmox
  (run-4c4a9507: 6 guests, run-e0309a7d: 3 guests) — its deploys/teardowns bounce the node's
  networking and can drop this range's guests mid-event" (run.log:7).

## Loose ends
- Whether `injects` FAIL here is the same defect as in run-1e99baac (cde-2026 also shows
  `injects : FAIL` at 22:19) — two competitions failing one gate points at the verify's inject
  check, not at a comp; needs the `.automated-tests/run-08401dde` tree, which is in another run dir.
- Whether the red director was restarted after the abort: run.log:10 says it is "restarted after
  the seed", and the abort came after the seed — unverifiable from this log.

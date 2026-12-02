# run-1f59bd06 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 21:31)

**One line:** A phase-7 resume forced past the engine's own phase-integrity guard
(`--force-from-phase`, state recorded phase 0) — it replayed the whole red staging path and died at
a brand-new sub-step: c3rberus's script-server fetch probe saw nothing back from team1's web01 in
10 attempts.

## Facts
- engine `origin/main` @ `507ae7f6bdc9` (`analysis/digests/run-1f59bd06.md:3`); log
  `/home/hna/tez-dashboard-data/runs/run-1f59bd06/run.log` (6 KB, no comp copy, no evidence tree).
- cmd: `create-competition.py --comp-dir .../run-4f8dce5f/comp --competition cde-2026
  --from-phase 7 --yes --teams 2 --scoring-vmid 1278 --team-identifiers 127,128
  --engine-mgmt-ip 10.0.0.251 --force-from-phase` (run.log:2).
- Banner says `Resuming from phase 7 (2 team(s), last completed phase 0)` (run.log:11) — the
  workspace's state document no longer recorded phases 1-6 as done.
- Target `https://10.0.0.150:8006` node proxmox datastore hdd tpl 955 engine-mgmt 10.0.0.251;
  red01 vmid 1661 @ 10.0.0.247; teams 127/128; Nakon bundle d84dc48ee651.
- Failure: phase 7 → `final.py:103` → `c3rberus_ops.stage:529 → _probe_fetch_source:458`
  (run.log:88-91). Window 21:31:23 → 21:41:10 ≈ 9 m 47 s (`dashboard.log`).
- No verdict/gate table (deploy run).

## What happened
Despite `last completed phase 0`, everything was still physically in place and marker-skipped: both
teams' AD domains already serving `mira-12x.corp.sus`, joins already done, both db01 credlist SQL
users re-ensured, red01 re-adopted at vmid 1661, sliver already running with 60 frozen payloads,
tlaloc seeded-but-not-started, c3rberus bootstrap complete. The new step was a reachability probe
of the c3rberus script server *from a team box*: ten retries
(`fetch-source probe retry 1/10 … 10/10`, run.log:48-57), all silent, then
`RuntimeError: fetch-source probe saw nothing from 192.168.127.4 after 10 attempts — script server
down? ('')`. The trailing `('')` is the resolved NAT source: empty, where run-24737a0d's log had
printed `boxes reach the script server as 10.0.0.251 (lab NAT source)` 7 h earlier.

## Findings
- [engine] `_probe_fetch_source` gives up with the answer in hand: the exception interpolates
  `nat!r` and it is empty (run.log:93). A blank NAT source is itself the diagnosis — the probe
  could not learn the box's seen-as address — but the message blames "script server down?".
  Evidence: run.log:88-93.
- [engine] `--force-from-phase` let a resume run whose own state said phases 1-6 "never ran"
  (compare run-5069a3bd at 20:54, refused by
  `ERROR: --from-phase 7 skips phases 1-6, but …/estate-state.json records phase 0 as the last one
  that completed`). The marker-skips prove the guard's premise was stale, not the state; the guard
  and the markers disagree about the same range. Evidence: run.log:11,15-31 vs run-5069a3bd run.log.
- [engine/comp] Progress is real but one step per head: this is the 4th distinct phase-7 failure
  signature in one day on one workspace — sudo (run-213a300e) → red_scoring auth (run-1b76723f,
  run-21514aa0) → IOC catalog (run-24737a0d) → fetch-source probe (this run). Evidence: the four
  run.log tracebacks, all `final.py:103 → c3rberus_ops.stage` with different stage() lines
  (319/353/387/492/529).
- [external service] The failing thing is the c3rberus script server / lab NAT path on red01 + the
  engine's red-segment rules, not Proxmox: every VM-layer step succeeded (run.log:36-47).
- [dashboard] No auto-reclaim (`grep run-1f59bd06 dashboard.log` = 3 lines); range left live and
  immediately re-used — resumes run-f9b92d32/94316d50/cc86fe06/3b8beaf3 in the same 20 minutes all
  targeted the same workspace and infra, and run-726b5e89 succeeded rc=0 at 23:25 from it
  (`dashboard.log`).

## Loose ends
- Whether team1 web01's box firewall/engine red-segment rules blocked the fetch, or the script
  server was genuinely down: run.log has no per-attempt detail, and there is no evidence tree here.
- Whether the state doc's phase counter was reset by the run that also rewrote the engine identity
  (run-2a86fd1f's "state written … against another host") — same workspace, ~50 min earlier,
  unprovable from this run's files.

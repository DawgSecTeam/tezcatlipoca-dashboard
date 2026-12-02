# run-4b8903eb — scrim-one / deploy (failed, rc=1, 2026-11-24 23:41)

**One line:** second attempt of the same scrim-one range; phase 7 red prep failed after cloning red01, because Gaia/Mythic on 10.0.0.242 never came up on 7443 — auto-reclaim then destroyed the 7 boxes and kept the templates.

## Facts
- engine `origin/prep-snapshot` @ 394b127bcf46; https://10.0.0.150:8006, proxmox/hdd, tpl 955, engine-mgmt 10.0.0.253; teams 1, scoring-vmid 3320, team id 158.
- duration 44.5 min (23:41:42 → 2026-11-25T00:26:11); fail at phase 7/8 `domains_and_final`; last build steps: all nakon final plans ok (dc01 8/8 steps, win02 1/1), credlist SQL users ensured, red01 vmid 1660 cloned from base-ubuntu24.04, disk 15G→58G.
- exit path (`run.log:344,372-381`):
```
  mythic      : gaia DEGRADED on 10.0.0.242 — reached install, auth, user, operation, assign, callback 192.168.158.1:80
RuntimeError: the Mythic step failed — no C2 on red01 (gaia auth: ... Cannot connect to host 10.0.0.242:7443 ...; gaia user create returned no password for tlaloc-74934b)
[dashboard] failed rc=1
[dashboard] auto-reclaim destroy submitted: run-4c04214b
```

## What happened
Same competition and placements as run-49ff5a54 (same comp dir lineage, engine rev 394b127 instead of a89c0fa), three hours later. The 7 boxes were built, domain misconfigs planted and final-stage nakon applied; red01 was cloned and its disk expanded for Mythic. Gaia then reported the C2 stack "DEGRADED" while claiming it reached install/auth/user/operation/assign/callback — and the very next check raised "no C2 on red01" with auth errors against 7443. The dashboard failed the run and submitted reclaim run-4c04214b, which destroyed the same 11 objects and kept the same 7 templates.

## Findings
- [engine] The C2 status line and the failure detail contradict each other: the operator-facing line says gaia DEGRADED *after* "reached install, auth, user, operation, assign, callback", the raised detail says auth never connected (`10.0.0.242:7443`) and "gaia user create returned no password". A DEGRADED C2 should not be reported as having reached every stage. Evidence: `run.log:344` vs `run.log:372-376`.
- [tlaloc] The Gaia venv is `gaia/.venv/lib64/python3.14/` — the same Python-3.14 stack that broke run-49ff5a54's payload freeze. The red tooling is not 3.14-clean in two independent places. Evidence: `run.log:373-376`; cross-ref `runs/run-49ff5a54/run.log:3935`.
- [engine] Two consecutive scrim-one deploy attempts (`run-49ff5a54` @ a89c0fa, `run-4b8903eb` @ 394b127) both die in `phase7_domains_and_final → plant_assume_breach` with a different C2 error each time: the rev change moved the failure, it did not remove it. Evidence: both traces, `deploy_lib/phases/final.py:92`.
- [engine] Auto-reclaim again used `--teams-only` and kept engine-template 3460 + goldens 3470-3475, so the templates cost is not lost (contradicts `known-issues: reclaim throws away the templates it built`). Evidence: `runs/run-4c04214b/run.log:2`, `:41-49`.
- [engine] Same-day repeat of the orphan refusal: the reclaim skips `team1-win02/team1-web01/team1-db01` (1720/1721/1722, tags `comp-scrim-one-light;run-166a1729`) as "likely ANOTHER run of this competition ID". Evidence: `runs/run-4c04214b/run.log:54-56`.
- [dashboard] `error` NULL and engine id run-f458f63c absent from the DB (row is run-4b8903eb); the whole failure chain exists only in run.log. Evidence: dashboard.sqlite3 `runs` row; `comp/estate-state.json §identity`.

## Loose ends
- Whether 10.0.0.242:7443 was a listener that never started or a dropped connection (the DEGRADED path continued, so the probe itself passed something) cannot be decided from this log; no red01-side log was collected.
- The three orphan VMs of run-166a1729 are now confirmed by two reclaims in one day; their owning range is not reaped by any run in this batch.
- The two scrim-one deploys are 17.5 h apart (run-49ff5a54 06:11, this run 23:41) and both spent ~18 min inside phase-7 red prep before failing; no run in the batch gets past that step on this comp.

# run-534ed5ca — snap-trial-c2 / deploy (succeeded, rc=0, 2026-11-16 15:36)

**One line:** single-team C2-matrix trial range deployed clean on 10.0.0.254 and held at start; the range was started and destroyed 42 minutes later by follow-up runs on the same workspace.

## Facts
- engine `origin/prep-snapshot` @ efefb47afe88; https://10.0.0.150:8006, proxmox/hdd, tpl 955, engine-mgmt 10.0.0.254; teams 1 (151), scoring-vmid 3300.
- duration 27.7 min (15:36:53 → 16:04:34); slowest ops `[4] snapshot` 21.4 s, `[2] wait_engine_ssh` 16.1 s, `[4] apply_team_boxes` 11.3 s; 1 team box + engine + 3 goldens; no injects.
- Compfile: `red.c2_engine sliver`, `red.c2_prep_transports https,dns`, `red.c2_dns_domain c2.snaptrial.range`, `assume_breach 1`, `assume_breach_depth 2`, `red01_vmid 3460`, `red01_ip 10.0.0.249`, `remote_access 0`.
- exit path (run.log tail):
```
  snap-trial-c2 is live
  START HELD:    the competition is NOT started — begin it with
[dashboard] succeeded rc=0
```

## What happened
This is the preparation half of the C2-matrix experiment: engine template, 3 goldens (Debian web front end) and the single team box built, the Sliver matrix frozen at deploy time, the range held at start so the test can begin deliberately. It succeeded at phase 8/8 in 27.7 min. The workspace was then driven by run-3e8ae2aa (`start`, 16:15) and run-28e04d7c (`destroy`, 16:17), whose teardown ("destroyed 6") is what the estate document now contains.

## Findings
- [dashboard] The deploy's estate view was replaced 13 minutes later by a destroy on the same workspace: `teardown.run_id=run-eb47dcd8`, `estate destroyed 6`, `updated_at=2026-11-16T16:18:49` while the deploy itself ended 16:04:34. `resources=0` today, so the run looks like it built nothing. Evidence: `comp/estate-state.json §teardown`; dashboard.sqlite3 row run-534ed5ca; DB rows run-3e8ae2aa/run-28e04d7c.
- [dashboard] Same id split as the rest of the batch: the workspace mints run-eb47dcd8 (estate identity, evidence set `run-eb47dcd8`, VM tags) and the dashboard stores run-534ed5ca; neither id is recorded on the other side. Evidence: `comp/estate-state.json §identity`, `comp/.automated-tests/index.json`.
- [comp:snap-trial-c2] The comp's purpose is the *second* arm (a prepared reset must reuse the frozen matrix instead of rebuilding), so a successful deploy is not the experiment's result — nothing in the DB separates "range built" from "matrix proven reused". Evidence: `comp/Compfile` scenario block; DB row stage=phase 8/8 seed.
- [engine] Preflight was quiet: no collision with the scrim-one-light layout that shares this node and the .254 engine slot (that range was held from run-4b30bf22 until 11-17). Evidence: `run.log` preflight lines, run-4b30bf22 teardown at 2026-11-17T16:46.

## Loose ends
- Whether the matrix was actually reused on the next arm needs the follow-up `redeploy`/`start` runs, which are outside this batch.
- The 4 golden vmids reserved by the Compfile comment (3440/3450-3459/3460) vs the 3 goldens actually built cannot be reconciled without the packet compile output.
- The `start` run (run-3e8ae2aa) that followed is a separate batch item; its log would show whether the range actually started cleanly before the 16:17 destroy.
- Cross-ref: run-5644b571 is the same range deployed again seven days later on the `main` ref.

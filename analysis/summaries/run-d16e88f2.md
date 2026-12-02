# run-d16e88f2 — scrim-one / deploy (failed, rc=1, 2026-11-24 06:08)

**One line:** A preflight that passed every range check died in 10 s on a malformed `box_vulns.json` entry in the run's own workspace copy — a raw JSON parse error, no VM touched.

## Facts
- engine `prep-snapshot` @ `a89c0faf6d6b`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (158); `scoring_vmid=3320`; mgmt 10.0.0.253.
- DB: created 06:08:50 → ended 06:09:02 = **10 s**; stage empty; rc=1; `error` column empty.
- Preflight that succeeded (`run.log:12-18`): 3 templates with cloud-init, all 7 box templates resolve, engine vmid 3320 / template 3460 / goldens 3470+ free, datastore 1166 GB free vs ~554 GB, vmbr0 present.
- Two IP checks were waived: `engine mgmt IP 10.0.0.253 — UNVERIFIED (3 running guest(s) have no agent ...) ; proceeding` and the same for `red01 IP 10.0.0.242` (`run.log:17-18`).
- Exit path (`run.log:58-66,68`): traceback through `infra/gates.py:281 catalog_gate` → `gates.py:253` `json.loads(vulns_path.read_text())` → `json.decoder.JSONDecodeError: Expecting ',' delimiter: line 117 column 13 (char 2805)` → `[dashboard] failed rc=1`.
- Workspace copy `comp/box_vulns.json` is 4684 B; the same file in `tezcatlipoca-competitions/scrim-one/` is 4712 B and parses; the only diff is line 116, where the copy has `"name":` with no value instead of `"name": "attacker-authorized-keys"`.
- Estate at exit: 0 resources, `last_phase=0`, no endpoint recorded — nothing was created.
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-24/run-d16e88f2/`; paths below are run-relative.

## What happened
The deploy reused the `scrim-one` competition, printed a clean effective target, and ran the whole capacity/template preflight. The catalog gate then read the run's workspace copy of `box_vulns.json` and crashed because one vulnerability entry lost its `name` string — the array still has `{"name":` followed directly by `"vars"`, so the JSON is truncated at exactly that value. Nothing was built; the run ended in 10 s with rc=1 and no error text in the DB. It was the first of five `scrim-one` deploy attempts in 20 hours (run-49ff5a54 followed three minutes later and ran 83 min).

## Findings
- [comp:scrim-one] `comp/box_vulns.json:116` has a `{"name":` entry with no value; the run's copy differs from the checked-in competition by exactly that one line (4684 B vs 4712 B) — any preflight that merely parses the catalog would catch it (`diff` of the two files).
- [engine] The catalog gate surfaces a bare `JSONDecodeError` with no file name: `gates.py:253` feeds `vulns_path.read_text()` straight to `json.loads`, so a competition-data defect looks like an engine crash and the message names a character offset, not the file (`run.log:58-66`).
- [engine] The IP preflight is fail-open for agentless guests: `engine mgmt IP ... UNVERIFIED ... proceeding` and `red01 IP ... UNVERIFIED ... proceeding because the Compfile sets it explicitly` (`run.log:17-18`). run-e6ac9353 shows the same check refusing a live occupant, so the gate only works when the occupant answers.
- [dashboard] The run record keeps `error=''` and `stage=''`; the only evidence of what failed is the log traceback, so `/api/runs` and the MCP poller see a generic failed deploy.

## Loose ends
- Whether the run's workspace copy was truncated when seeded or edited in place: the data-dir source (`tez-dashboard-data/competitions/scrim-one/box_vulns.json`) is now 4712 B and parses, but its mtime (2026-11-25) is after the run.
- Why three of the node's guests had no agent at preflight; the engine declined to check their addresses and proceeded.

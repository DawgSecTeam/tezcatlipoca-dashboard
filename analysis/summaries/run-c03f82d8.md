# run-c03f82d8 — scrim-one-light / scrim (failed, rc=1, 2026-11-12 04:08)

**One line:** The scrim's staging deploy was refused by the nakon catalog check 27 s in: `web01` pins `attacker-authorized-keys` as a bare name, and that plant requires `PUBLIC_KEY`/`USERNAME` vars.

## Facts
- engine ref `main` @ `1351dec31cf1`; comp `scrim-one-light`; 2 teams; `--keep-templates`; `duration_min 60`, `cycle_timeout 900`; no scoring vmid / team identifiers given.
- DB: created 04:08:08, started 04:08:09, ended 04:08:36 → **27 s**; `state=failed`, `rc=1`, **`stage=''`, `error=null`**.
- Catalog check output (`run.log:9-40`): 2 teams' boxes; on `web01` 14 selected plants, `1 error(s), 6 warning(s)`:
  ```
  13:      error   attacker-authorized-keys: requires var(s) PUBLIC_KEY, USERNAME (a bare name supplies no vars), so the plant would fail mid-deploy. Pin it as {"name": "attacker-authorized-keys", "vars": {"PUBLIC_KEY": "<value>", "USERNAME": "<value>"}} in box_vulns.json/box_services.json, or drop it.
  40:    [nakon] 1 error(s), 6 warning(s)
  ```
- Exit path (`run.log`):
  ```
  32:RuntimeError: deploy failed rc=1; stderr tail: ERROR: nakon catalog check reported errors for this competition's pins — fix or trim box_vulns.json/box_services.json before deploying (details above).; full log: .../untagged-20261112-090809/deploy.log; fix and resume with --skip-deploy/--from-phase
  34:[dashboard] failed rc=1
  ```
- Failure point: `engine/scrim/staging.py:167 stage_deploy` (called from `scrim/cli.py:182`) — raised before any VM was built.
- Estate: `last_phase=0`, `resources=[]`, `mgmt_ip=None`; nothing to reclaim.
- `.automated-tests/` holds only the set dir `untagged-20261112-090809` — **no `index.json`** (unlike every other run in the batch).
- Same pin error, different comp: **run-bbf79e32** (snap-trial, 2026-11-13) fails identically on `web01`.

## What happened
The scrim staged a deploy. The engine's preflight passed (nothing was built yet) and it moved into the nakon catalog check, which resolves each selected plant against its declared vars. Five of the six web01 pins were warnings ("has no description"); `attacker-authorized-keys` was an error because the pin supplies only a slug, but the plant needs `PUBLIC_KEY` and `USERNAME` and would have failed mid-deploy. The catalog check refused, `stage_deploy` raised `RuntimeError: deploy failed rc=1`, and the scrim exited 27 s in. The workspace was left clean (no resources, `last_phase=0`), but the evidence tree is half-written: a test folder with no `index.json` index at the `.automated-tests/` root, so nothing in the dashboard can list the attempt.

## Findings
- [comp:scrim-one-light] `box_vulns.json`/`box_services.json` pin `attacker-authorized-keys` on `web01` as a bare name; the plant requires `{"PUBLIC_KEY", "USERNAME"}` vars, so the pin can never deploy (`run.log:13`). Same defect in `snap-trial` (`run-bbf79e32/run.log:22`) — the bad pin is being copied between comps, worth a lint over the competitions repo.
- [comp:scrim-one-light] 5 more pins have no description, so a set-chooser has only the slug and the script (`run.log:29-35`) — warnings today, but the same class of drift as the error.
- [engine] The catalog check is good and names the exact fix, but it fires from inside `staging.stage_deploy` after the run has "started", so the DB row carries no stage and no error (`stage=''`, `error=null`) — the operator sees a 27-second failed scrim with no reason.
- [engine] The wrapped error is a single unbroken line containing the whole remedy, the deploy.log path and the resume flags (`run.log:32`); it is the only place the reason appears in the dashboard run log (the catalog detail exists only in the full `deploy.log`).
- [harness] On an early staging failure the harness leaves the set folder `untagged-20261112-090809` but never writes `.automated-tests/index.json` (`comp/.automated-tests/` has no index.json), so the attempt is not registered for the artifacts UI/report path.
- [dashboard] Failed scrim at 27 s: `rc=1` recorded, `error` empty, no stage event, no verdict — nothing distinguishes "pins refused" from "engine crashed".

## Loose ends
- The digest reports this run as "comp workspace present + estate doc" with `run_id=run-711c348c`; that id appears nowhere on disk (no run dir, no evidence set), so the estate stamp for this attempt is unverifiable.
- `--keep-templates` was passed although no template was built; harmless, but it means the flag cannot be used as evidence of template reuse in this run.

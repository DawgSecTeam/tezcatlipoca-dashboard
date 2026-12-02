# run-bbf79e32 — snap-trial / deploy (failed, rc=1, 2026-11-13 13:12)

**One line:** Preflight was clean, then the nakon catalog check refused the deploy because `web01`'s `attacker-authorized-keys` pin has no `PUBLIC_KEY`/`USERNAME` vars — the identical defect that kills `scrim-one-light`.

## Facts
- engine ref `prep-snapshot` @ `c225f0c82897`; comp `snap-trial` (1 Debian web box, `red.c2 off`, `assume_breach_depth 1`, `red01_vmid 3460`, `red01_ip 10.0.0.249`); 1 team (151); scoring vmid 3300; mgmt 10.0.0.254.
- DB: created 13:12:31, started 13:12:32, ended 13:12:55 → **23 s**; `state=failed`, `rc=1`, **`stage=''`, `error=null`**.
- Preflight (all PASS, `run.log:28-34`): 1 box template has a cloud-init drive; "all 1 box template(s) resolve; engine base image vmid 955 present"; "engine vmid 3300, engine template 3440, golden vmids 3450+, all team vmids, and team bridges are free"; "datastore 'hdd' 1238 GB free vs ~170 GB needed"; "management bridge vmbr0 exists".
- Two preflight reads are UNVERIFIED but proceed (`run.log:33-34`):
  - `engine mgmt IP 10.0.0.254 — UNVERIFIED (3 running guest(s) have no agent: 137, 148, 165); proceeding because TEZ_ENGINE_MGMT_IP is set explicitly`
  - `red01 IP 10.0.0.249 — UNVERIFIED (same three guests); proceeding because the Compfile sets it explicitly`
- Failure (`run.log:22`, `:27`, `:29`):
  ```
  22:  error   attacker-authorized-keys: requires var(s) PUBLIC_KEY, USERNAME (a bare name supplies no vars), so the plant would fail mid-deploy. Pin it as {"name": "attacker-authorized-keys", "vars": {"PUBLIC_KEY": "<value>", "USERNAME": "<value>"}} in box_vulns.json/box_services.json, or drop it.
  27:  ERROR: nakon catalog check reported errors for this competition's pins — fix or trim box_vulns.json/box_services.json before deploying (details above).
  29: [dashboard] failed rc=1
  ```
- Catalog summary: `[nakon] 1 error(s), 2 warning(s)` (`run.log:26`) — 2 warnings, not the 6 in the scrim-one-light variant.
- Estate: `last_phase=0`, `resources=[]`, nothing built.

## What happened
This is the intended order of operations working: seed the workspace, run every preflight gate (template presence, vmid/bridge collisions, datastore headroom, mgmt bridge), and only then the nakon catalog resolution. All five preflight gates passed — including a *positive* statement that engine vmid 3300, template 3440, goldens 3450+ and the team bridges are free — and two address checks passed with an explicit UNVERIFIED warning instead of a refusal. The catalog check then found `web01` pinning `attacker-authorized-keys` as a bare slug although the plant requires `PUBLIC_KEY` and `USERNAME`; with 1 error and 2 warnings it refused the whole deploy. Nothing was created, and the dashboard recorded a 23 s failure with no stage and no error.

## Findings
- [comp:snap-trial] `attacker-authorized-keys` pinned on `web01` with no vars (`run.log:22`); the plant cannot deploy. Same pin, same error, in `scrim-one-light` (`run-c03f82d8/run.log:13`) — a cross-comp copy of one bad pin, so a lint over all `box_vulns.json`/`box_services.json` would catch both.
- [engine] The ordering is right (all preflight before mutation) and the catalog error names the exact fix; this is the behaviour other failures in the batch lack.
- [engine] `Preflight: engine vmid 3300, engine template vmid 3440, golden vmids 3450+ ... are free` (`run.log:30`) is a *collision check against the cluster*, yet `scrim-one-light` (deployed 4 days later) claims the same block in its Compfile and `run-b3a3cb12` deployed red01 at vmid 1660 — the free-check works per-deploy but nothing prevents two comps from reserving the same numbers in their definitions.
- [engine] Both IP checks degrade to "UNVERIFIED ... proceeding because X is set explicitly" when a guest has no agent (`run.log:33-34`), naming three unrelated guests (137 `testing-nix`, 148 `example`, 165 `VM 165`). With `TEZ_ENGINE_MGMT_IP`/Compfile values always set, this warning can never refuse — it is advisory only, and a real IP collision with an agentless VM would deploy.
- [dashboard] 23 s failure, `stage=''`, `error=null`; the preflight's clean pass plus a catalog refusal is not storable, so the row cannot be told apart from a crash.
- [dashboard]/[harness] No evidence set and no `index.json` for this run (unlike the scrims), so the failed deploy leaves only `run.log` + the definitions copy.

## Loose ends
- `red.c2 off` yet `assume_breach_depth 1` and a `red01_vmid`/`red01_ip` pinned in the Compfile: whether red01 would have been built at all is not shown (refusal happened before any VM), so the Compfile's "seed still runs (depth 1 stops after the implant stage)" comment is untested here.
- The 2 warnings on web01 (missing descriptions) are the same class as the catalog error and would grow into errors if the pin-vars feature tightens.

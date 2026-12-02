# run-e1bf09a0 — hsval-20261008 / deploy (failed, rc=1, 2026-11-08 23:12)

**One line:** The headscale-validation competition was deployed on a profile with no headscale block, so remote access refused the range three seconds in — exactly the path the competition exists to exercise.

## Facts
- engine `main` @ `c80c57a0cb52`; node `proxmox`, endpoint `https://10.0.0.150:8006`; datastore `hdd`, template 955; 1 team (181); `scoring_vmid=2600`; mgmt 10.0.0.250 intended.
- DB: created 23:12:11 → ended 23:12:16 = **3 s**; rc=1; stage empty; estate 0 resources, `last_phase=0`, no mgmt IP recorded.
- Target printed before the refusal (`run.log:11`): `Effective target: endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.250`.
- Exit path (`run.log:12-14`): `ERROR: remote access is enabled but TEZ_HEADSCALE_URL, TEZ_HEADSCALE_SSH_HOST, TEZ_HEADSCALE_SSH_USER, TEZ_HEADSCALE_SSH_PASSWORD not set. Add the headscale block to the config profile (tezcatlipoca.example.toml and docs/remote-access.md).` … `[dashboard] failed rc=1`.
- `comp/Compfile` is three lines (name / "headscale remote-access validation" / difficulty 3) and does not set `remote_access 0`; the range therefore inherits the deploy-time default, which requires the headscale profile block.
- The whole workspace was copied (boxes.json, box_services.json, box_vulns.json, people.json, users.json present), so the competition is real; only the profile is missing.
- Paired run: run-fc1a7469 (two minutes later, same rev, `splunk-scenario`) failed at `vendor/nakon`.
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-08/run-e1bf09a0/`; paths below are run-relative.

## What happened
The deploy resolved the competition, printed the effective target, and immediately hit the remote-access precondition. `_headscale_env()` (`net/remote_access_ops.py:321-330`) collects the four `TEZ_HEADSCALE_*` settings, finds all four empty and raises `SystemExit` before any API write. The refusal is correct and fast; the problem is that the only competition whose scenario is headscale validation cannot run without a config block nobody supplied, and the failure is recorded as a generic rc=1.

## Findings
- [engine] The headscale precondition is all-or-nothing with no dry mode: a competition that exists to *validate* remote access requires a populated headscale block even for a validation deploy (`net/remote_access_ops.py:321-330`; `run.log:12`).
- [comp:hsval-20261008] The Compfile is three lines with no `remote_access` directive (the box/team layout lives in `boxes.json`/`users.json`), so the run exercises only the default remote-access path and cannot prove headscale end to end (`comp/Compfile`).
- [dashboard] The digest for this run lost the decisive wording: `analysis/digests/run-e1bf09a0.md:12` shows `... TEZ_HEADSCALE_SSH_PASSWORD=<redacted> set`, inverting "not set". `analysis/make_digests.py:15`'s `SECRET` regex matches the *name* `PASSWORD` plus the following space and swallows the word "not"; the raw line (`run.log:12`) is correct.
- [engine] No preflight distinguishes "remote access requested but unconfigured" from a generic rc=1: the run ends in 3 s with no `stage`, and the inventory cannot tell this apart from a cluster refusal.
- [harness] The failure names the config file and the docs, so the remedy is discoverable; this is a setup gap, not a defect in the range code.

## Loose ends
- Whether a headscale profile existed anywhere on the host at the time; `dashboard/config.engine_env_file()` returns None in this shell, so the service's profile cannot be inspected from the archived run.
- Whether hsval-20261008 has any other purpose than headscale validation; its scenario line is the only description.

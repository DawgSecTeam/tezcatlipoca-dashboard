# run-4f8dce5f — cde-2026 / scrim (failed, rc=1, 2026-11-12 23:22)

**One line:** a 120-min cde-2026 scrim never started: its staging deploy hard-failed in phase 4 on a Fedora golden clone that came up with no IPv4, after the deploy had already "tolerated" that same box as a degradation.

## Facts
- engine `origin/main` @ e9a876f7f239; https://10.0.0.150:8006, proxmox/hdd, tpl 955, engine-mgmt 10.0.0.251; teams 2 (127,128), scoring-vmid 1278, `--keep-templates`, duration-min 120.
- duration 32.6 min (23:22:05 → 23:54:44); the whole run.log is 54 lines, the real work log is `comp/.automated-tests/untagged-20261113-042206/deploy.log` (166 KB).
- goldens cloned from `base-windows-server` (ftp01), `base-fedora44` (web01, vmid 1430), `base-ubuntu24.04` (db01) — deploy.log:1262-1264; team boxes on 192.168.127.0/24.
- exit path (`run.log:8-20,51-54`):
```
        WARNING: 192.168.127.242 not reachable within timeout — continuing
          guest agent (vmid 1430): has NO IPv4 address on any interface; cloud-init (cloud-init status unavailable)
      [!] Deploy failed during phase 4 of 'CDE-2026'.
RuntimeError: could not set SELinux permissive on Fedora golden golden-web01 (192.168.127.242): rc=255 Stdio forwarding request failed: Session open refused by peer
[dashboard] failed rc=1
```

## What happened
Preflight passed, goldens were cloned and the two team subnets were being brought up. `golden-web01` (vmid 1430, `base-fedora44`) came up with no IPv4 at all; the deploy logged that as "1 tolerated failure(s) … continuing" and recorded it as a `degradations` entry. One step later the mandatory "Setting SELinux permissive on 1 Fedora golden box(es)" selected the same box, ssh failed (`rc=255 Stdio forwarding request failed`), and the deploy aborted in phase 4 with the resume hint `--from-phase 4`. The dashboard recorded failed rc=1; no auto-reclaim ran (the action is a scrim, not a deploy).

## Findings
- [engine] The "tolerated failure" model is not tolerant: the box the deploy chose to continue past (vmid 1430, no IPv4) is re-selected by `set_fedora_selinux_permissive` one step later and hard-fails the run. The tolerance summary is even printed above the failure it caused. Evidence: `run.log:8-9`, `:13`, `:15-20`, `:51`.
- [engine] The clone had `has NO IPv4 address on any interface` and `cloud-init status --wait exited 255` with an empty message — a networking/cloud-init failure on a `base-fedora44` clone that the engine reports as a warning only. Evidence: `run.log:9`, `:12`; `deploy.log:1263`.
- [dashboard] A `scrim` whose staging deploy fails gets **no** auto-reclaim (only `deploy` rows do): this run ends `[dashboard] failed rc=1` with no reclaim line, unlike `run-49ff5a54/run.log:3940`. The half-built range (goldens + the cloned team boxes) stayed until the next run's harness teardown recorded `estate destroyed 12` at `2026-11-14T01:29:54`, ~26 h later. Evidence: `run.log:54`; `comp/estate-state.json §teardown`.
- [dashboard] Scrim runs collapse to one stage value: `stage=deploy` for a failure that happened in phase 4/8, and `error` NULL. The phase is only recoverable from run.log. Evidence: dashboard.sqlite3 row run-4f8dce5f; `run.log:19`.
- [engine] The failure text mixes the two tools: the deploy prints "Resume with: create-competition.py --from-phase 4", then the stack appends "fix and resume with --skip-deploy/--from-phase", which are scrim flags. Neither is a command an operator can paste as printed. Evidence: `run.log:19-20` vs `run.log:32`.
- [comp:cde-2026] The Fedora box is the only Fedora golden in the range and it is the one that failed to network — web01 is the single-point clone risk on this comp (`base-fedora44`, deploy.log:1263).

## Loose ends
- The next scrim in this workspace (`untagged-20261113-042206`, same engine rev) adopted the half-built range; whether it tested against the IPv4-less web01 cannot be proven from this run.
- The estate doc here is from the *later* run-9b5c556a (last_phase=8), so this run's own partial state was overwritten before review.

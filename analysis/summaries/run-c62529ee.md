# run-c62529ee — cde-2026 / resume_deploy (failed, rc=1, 2026-11-17 20:06)

**One line:** red01 (vmid 1661) never accepted SSH at 10.0.0.247 — cloud-init's package upgrade left ssh.socket stopped and the agent could not start it.

## Facts
- engine `main @ 0e32153`; run.log 4 KB.
- Exit: `phases/final.py:103` → red01 creation → `RuntimeError: red01 vmid 1661 never accepted SSH at 10.0.0.247 — cloud-init's package_upgrade can leave ssh.socket stopped, and the agent could not start it`.

## What happened
A known Ubuntu cloud-init failure mode: the package upgrade restarts/stops `ssh.socket` and the guest agent cannot revive it, so the red box is up but unreachable. The deploy aborts at phase 7.

## Findings
- [engine] The message names the exact mechanism and the vmid/IP — the best-written failure in the red-provisioning family. The fix it implies (a cloud-init `runcmd` that re-enables ssh.socket, or `package_upgrade: false`) is not applied, though.
- [engine] red01 vmid 1661 is *the* vmid every cde-2026 resume adopts (`adopting vmid 1661`); a boot-time ssh failure on that one box blocks every attempt, which is consistent with the day's six cancels.
- [engine] No retry: a single SSH wait and abort. The box was running (`status` not printed but implied); one guest-agent restart would have recovered it.

## Loose ends
Whether the same red01 image is used by scrim-one (which also adopts vmid 1660/1661) — if so, this is a shared golden defect.

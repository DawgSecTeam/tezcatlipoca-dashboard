# run-2bb18c7f — vyos-smoke / deploy (failed, rc=1, 2026-11-24 07:41)

**One line:** 22-minute deploy died in phase 7: red01's IP could not be chosen because two agentless lab guests anywhere on the mgmt bridge make the whole red band unverifiable.

## Facts
- engine `origin/prep-snapshot` @ a89c0faf6d6b; 1 team (159), scoring vmid 3340, mgmt 10.0.0.253; boxes fw01 (vyos) + web01; no `red01_ip` pin in Compfile
- duration 22m33s (07:41:24 -> 08:03:55); phases 1-6 ok (`firewalls_bootstrapped: true`), phase 7 aborted
- exit path (run.log:3349-3351):
  `raise RuntimeError(f"no free address in the red band for red01 "`
  `RuntimeError: no free address in the red band for red01 (uncheckable: ['230 (wr-3-wrt on proxmox)', '231 (wr3-wabbit on proxmox)'])`
  then `[dashboard] failed rc=1` and `[dashboard] auto-reclaim destroy submitted: run-017cac40` (run.log:3355)
- estate at failure: resources = engine_template 3480 + golden-web01 3491, teardown "destroyed 6", `run.last_phase: 6`
- DB row: failed, rc=1, stage `phase 7/8 domains_and_final`, error NULL

## What happened
The deploy built the engine template, the scoring engine, golden-web01 and the team boxes, bootstrapped the VyOS firewall (phase 5: live set-command apply + engine cutover), and ran the pre-domain pass. Phase 7 then tried to place red01, found the Compfile has no `red01_ip`, and asked `infra/collisions.select_red_ip` for a free address in 10.0.0.240-249.
That function returns "no address" whenever any running guest's IPv4 cannot be read (no guest agent), regardless of where the guest sits — here two lab VMs at .230/.231, outside the band. The deploy therefore aborted after ~22 minutes of work, and the automatic teams-only reclaim destroyed 6 resources.

## Findings
- [engine] The red-band scan is not band-scoped: `running_guest_ips` flags *any* agentless guest on the mgmt bridge, so `.230/.231` blocks `.240-.249`. A single lab VM anywhere on vmbr0 without qemu-guest-agent disables red01 placement for every comp that does not pin an address. Evidence: run.log:3351 + engine `infra/collisions.py:226-242`, `:186-210`.
- [engine] The 22-minute cost is avoidable: nothing checks red-band availability at preflight; the check runs only when phase 7 asks. Evidence: run.log:12-20 (preflight) vs run.log:3349 (failure).
- [engine] The reclaim is clean: `--teams-only` kept engine-template 3480 and golden-web01 3491 and destroyed 6 (2 boxes, engine, 3 bridges). Evidence: run-017cac40/run.log:16 ("Mode: teams-only (templates kept)"), :53-54.
- [engine] This **contradicts** `docs/known-issues.md` §"A failed deploy's reclaim throws away the templates it built": the reclaim here (and in run-fdbfef6c) is teams-only and preserves the goldens/engine template. The doc should be updated.
- [comp:vyos-smoke] Unlike snap-trial and scrim-one, this Compfile pins no `red01_ip`, which is exactly the escape hatch the other comps use against this failure. Evidence: comp/Compfile (no red01 line) vs run-147f9f88/run.log:19.
- [dashboard] failure reason lost: `error` NULL on the row, so the run list cannot say "red band uncheckable".

## Loose ends
- Whether `red01_ip 10.0.0.24x` is actually free on vmbr0 cannot be verified from the run dir; the refusal means nobody checked.

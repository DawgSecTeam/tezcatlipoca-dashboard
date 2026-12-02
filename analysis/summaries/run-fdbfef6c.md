# run-fdbfef6c — scrim-one / deploy (failed, rc=1, 2026-11-25 01:08)

**One line:** 51-minute deploy failed in phase 7 when the fresh red01 clone's guest agent stopped answering exec-status; the whole range was reclaimed teams-only.

## Facts
- engine `origin/prep-snapshot` @ e45a36261441; 1 team (158), scoring vmid 3320, mgmt 10.0.0.253; 7 boxes (dc01, win02, web01, mail01, db01, splunk01, fw01); red01 vmid 1660 (derived), Compfile pins `red01_ip 10.0.0.242`
- duration 51m04s (01:08:46 -> 01:59:47); phases 1-6 ok (`firewalls_bootstrapped: true`), phase 7 aborted at red01 provisioning
- exit path (run.log:417): `requests.exceptions.HTTPError: 500 Server Error: VM 1660 qga command 'guest-exec-status' failed - got timeout … pid=921`, at `red/red01_ops.py:326 -> _exec(… "timeout 300 cloud-init status --wait …", 330)`; then `[dashboard] failed rc=1`, `[dashboard] auto-reclaim destroy submitted: run-9775f77a` (run.log:421)
- estate: resources = engine_template 3460 + 6 goldens (3470-3475), teardown "destroyed 11"; preflight already warned red01 IP UNVERIFIED (.242 shared with 4 agentless guests, run.log:25)
- DB row: failed, rc=1, stage `phase 7/8 domains_and_final`, error NULL

## What happened
Phases 2-4 built the engine template and all seven goldens; phase 5 pushed the pfSense config and cut the engine over; phase 6 hardened services and finished the Windows AD plants (dc01 forest team158.local, misconfig bundle all green). Phase 7 then cloned red01 (vmid 1660), started it, and the guest agent answered the initial ping — but the first `cloud-init status --wait` exec lost its exec-status poll: Proxmox returned 500 "got timeout" after the transport retries. The re-attach loop only recovers from "lost exec pid", so the run aborted instead of re-waiting.
The auto-reclaim then collected evidence (engine capture recorded 1 error), destroyed red01, the 7 boxes, engine and 3 bridges (11 items) and kept the 6 goldens + engine template.

## Findings
- [engine] red01's first guest exec is fatal on a qga exec-status timeout. `wait_for_guest_agent(timeout=420)` passed, then `_exec` raised; the `for attempt in range(3)` retry re-arms only on `"lost exec pid"` (engine `red/red01_ops.py:326-333` at e45a362), so a busy cloud-init on a fresh clone kills phase 7. Evidence: run.log:392-417.
- [engine] This is a known-recurring shape, not a one-off: this comp's own Compfile notes vmid 1660's c2-prep hung 70+ minutes on 11-11, and that comment is why `red.c2_engine mythic` is pinned. Evidence: comp/Compfile §red.c2_engine comment.
- [engine] Again a 51-minute failure at the last phase; the reclaim kept the 6 goldens and the engine template (teams-only), so the retry is cheap. Evidence: comp/estate-state.json resources + run-9775f77a/run.log:21,42-48.
- [dashboard] error NULL on a failure whose only description is a qga timeout in the log; ops cannot triage from the run list.
- [tlaloc] tlaloc was never staged on red01 (the destroy's capture of `/var/lib/tlaloc` failed), so a failed red01 provisioning leaves no red-side artefact to explain it. Evidence: run-9775f77a/run.log:10-13.

## Loose ends
- Whether vmid 1660 is a poisoned vmid (its template/volume or its qga channel) or simply a slow first boot cannot be decided here; the comp comment and this failure point at 1660 specifically.

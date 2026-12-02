# run-3b8beaf3 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 21:21)

**One line:** A resume died in c3rberus staging when its fetch-source probe saw nothing from 192.168.127.4 after six attempts and printed an empty NAT repr.

## Facts
- engine `main @ e84a5ad`; run.log 5 KB; no `comp/` copy.
- Exit chain: `phases/final.py:103` → `red/c3rberus_ops.py:529 stage` → `:458 _probe_fetch_source` → `RuntimeError: fetch-source probe saw nothing from 192.168.127.4 after 6 attempts — script server down? ('')`.
- The `('')` in the message is the NAT value the probe captured: empty.

## What happened
Phase 7's c3rberus staging probes a fetch source from inside the red box before arming it. Six attempts against 192.168.127.4 (team1 web01) returned nothing and the resume aborted, leaving the deploy held mid-phase-7.

## Findings
- [engine] The probe's diagnostic is nearly useless: `script server down? ('')` — the NAT value it interpolates is empty, so the operator cannot tell whether the source was unreachable, unconfigured, or mis-rendered (the empty repr is itself the bug).
- [engine] Six attempts with no backoff are spent inside a resume; the message gives no URL, port, or command that was tried.
- [engine] Same c3rberus-staging family as run-3a343726 (scoreboard inventory) and run-327c994e (login 401): three different failure modes in one component account for most of the cde-2026 resume failures.

## Loose ends
Whether 192.168.127.4 was reachable at all at 21:21 (the deploy's own earlier phases would have said) is not in this dir.

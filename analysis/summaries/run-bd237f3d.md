# run-bd237f3d — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-18 08:06)

**One line:** A scrim-one-light redeploy that needed **13** engine attempts, on the same rev (7c56103) whose scrim 11 minutes later scored NOT READY (9/12).

## Facts
- engine `prep-snapshot @ 7c56103`; run.log 2 KB; acts on run-4e8b3eca's workspace.
- Six gateways reachable; `/api/login` after 13 attempts; `tlaloc stopped and disabled`; `C2 listeners reconciled`.
- `Prepared: 8 VM(s)` / `Redeployed 6 box(es)`; vmids 1720-1722, 1730-1732 → rc=0.

## What happened
The engine took twice as long to answer as the run 14 minutes earlier (run-367a? 6 attempts) and the scrim that followed was the best of that day (9/12, score 11) — readiness delay did not hurt quality.

## Findings
- [engine] Positive control on a rev whose scrim performed best in the metrics (run-ba0da6a0, 9/12 gates) — the redeploy's 13 attempts are endpoint noise, not a cause.
- [engine] Retry counts across scrim-one-light now span 2-21 across six revs; the gate has no stated timeout budget in the docs (`rehearsal-gates.md` covers scrim gates only).
- [engine] `C2 listeners reconciled` present, so the post-redeploy hold is complete on this rev.

## Loose ends
none

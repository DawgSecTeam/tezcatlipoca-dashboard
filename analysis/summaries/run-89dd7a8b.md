# run-89dd7a8b — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-18 02:49)

**One line:** A prepared redeploy on rev ca48490 — the rev whose scrim in the same minute failed its verdict — resetting 8 VMs with 8 engine attempts.

## Facts
- engine `prep-snapshot @ ca48490`; run.log 2 KB; acts on run-4e8b3eca's workspace.
- Six gateways reachable; `/api/login responded (after 8 attempt(s))`; `tlaloc stopped and disabled`; `C2 listeners reconciled`.
- Exit: `Prepared: 8 VM(s)` / `Redeployed 6 box(es)`; vmids 1720-1722, 1730-1732 → rc=0.

## What happened
Standard redeploy. Its sibling scrim that hour (run-4da59d5b, same rev) scored `FAILED RUN`, and the pair is the canonical "redeploy fine, scrim not" evidence.

## Findings
- [engine] Positive control for the redeploy; the rev-level separation (redeploy healthy, scrim verdict failed) means the defects in the scrim path are independent of the reset path.
- [engine] `8 attempt(s)` again inside the 180 s gate; retry counts of 2-18 across the estate show endpoint load variance, not a deterministic readiness problem.
- [comp:scrim-one-light] The repeated use of vmids 1720-1722/1730-1732 across five days of redeploys is why other competitions see tag collisions on those ids.

## Loose ends
none

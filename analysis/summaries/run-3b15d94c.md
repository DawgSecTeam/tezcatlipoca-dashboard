# run-3b15d94c — splunk-scenario / redeploy (succeeded, rc=0, 2026-11-24 11:26)

**One line:** A prepared-mode redeploy reset 5 VMs, held the range with tlaloc stopped and C2 reconciled, and reported "Redeployed 3 box(es)" — three numbers, one action.

## Facts
- engine `prep-snapshot @ 5142f20`; run.log 2 KB; acts on run-7ca90c31's workspace.
- Rollbacks: `team1-splunk01`, `team1-win01`, `team1-web01`, `red01`, `engine` (5 VMs).
- Gateways: `192.168.160.3/.2/.4 reachable`; `http://10.0.0.253/api/login responded (after 5 attempt(s))`.
- `red01: tlaloc.service stopped and disabled — the range is held`; `red01: C2 listeners reconciled onto the main server`.
- Exit: `Prepared: 5 VM(s) reset to the built-but-unarmed state` / `Redeployed 3 box(es) in mode 'prepared'` → `[dashboard] succeeded rc=0`.

## What happened
The redeploy did the work correctly and then described it three different ways in one screen: 5 VMs reset, 3 boxes redeployed, 2 infrastructure VMs (red01, engine) rolled back as part of it.

## Findings
- [engine] Count vocabulary is inconsistent across one run (`5 VM(s)` vs `3 box(es)`); on the run page's Teams tab an operator sees "3 boxes" for an action that also rolled the engine and red01 — the same mismatch appears in run-3cd6a4f4 (`Prepared: 8 VM(s)` vs `6 box(es)`).
- [engine] Tlaloc is stopped and disabled on redeploy (`the range is held`) — correct for the prepared state, but it means a redeploy silently disarms red until a `start`, and nothing in the exit banner says red is disarmed.
- [engine] `responded (after 5 attempt(s))` is printed without the wait time; the retry count is the only signal that the engine was slow.

## Loose ends
none

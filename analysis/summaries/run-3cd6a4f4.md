# run-3cd6a4f4 — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-18 03:42)

**One line:** A prepared-mode redeploy of a 2-team scrim-one-light range reset 8 VMs across 6 boxes, held red, and had the engine respond after 7 attempts.

## Facts
- engine `prep-snapshot @ 7c56103`; run.log 2 KB; acts on run-4e8b3eca's workspace.
- Gateways all reachable: `192.168.152.3/.4/.6`, `192.168.153.3/.4/.6`; `http://10.0.0.254/api/login responded (after 7 attempt(s))`.
- `red01: tlaloc.service stopped and disabled — the range is held`; `C2 listeners reconciled onto the main server`.
- Exit: `Prepared: 8 VM(s) reset` / `Redeployed 6 box(es)` → `[dashboard] succeeded rc=0`.

## What happened
Same pattern as run-3b15d94c on a bigger range: everything reset, red held, engine confirmed, and the count vocabulary split between 8 VMs and 6 boxes.

## Findings
- [engine] `7 attempt(s)` for the engine to answer after a full-range rollback is the slowest in this batch; the retry loop works but is the only thing standing between a redeploy and a false failure.
- [engine] Count mismatch again (`8 VM(s)` vs `6 box(es)`) — reproducible, so it is a message defect, not an accident (see run-3b15d94c).
- [comp:scrim-one-light] The 6 team boxes here (vmids 1720-1722, 1730-1732) are the same vmids batch C1 found colliding with `vyos-smoke`/`cde-2026` tag ownership, and the same ones run-84f36292 records — this range's identity is the estate's most-reused.

## Loose ends
Whether the 2 non-box VMs rolled back (`red01`, `engine`) are counted as "8" or the number includes bridges; the log labels them as VMs, so the count is true but the noun is wrong.

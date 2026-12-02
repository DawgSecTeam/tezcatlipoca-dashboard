# run-91e0f77b — scrim-one-light / redeploy (succeeded, rc=0, 2026-11-16 19:20)

**One line:** The slowest scrim-one-light redeploy in the estate — **21** engine attempts — on rev 3216149, the same rev whose scrim (run-a745a946) was scored NOT READY.

## Facts
- engine `prep-snapshot @ 3216149`; run.log 2 KB; acts on run-4b30bf22's workspace.
- Six gateways reachable; `/api/login responded (after 21 attempt(s))`; `Prepared: 8 VM(s)` / `Redeployed 6 box(es)` → rc=0.
- No `tlaloc.service stopped/disabled` and no `C2 listeners reconciled` line on this rev.

## What happened
The readiness gate took 21 tries (~210 s) and still returned inside its 180 s... i.e. the retry interval is shorter than 10 s here, or the timeout counts differently. Either way it is the closest miss in the estate.

## Findings
- [engine] The `(after N attempt(s))` count is the only readiness metric printed and it is not comparable across revs (21 here vs 18 on run-86343625 vs 2 on run-8380ea0c) — the retry interval is not stated, so the counts cannot be turned into seconds.
- [engine] This rev (3216149) predates the `tlaloc hold` + `C2 reconcile` lines; a redeploy on it leaves the range reset but with no explicit red hold — the rev-level behaviour change matters for what "prepared" means.
- [engine] Positive: the gate held and the redeploy completed.

## Loose ends
none

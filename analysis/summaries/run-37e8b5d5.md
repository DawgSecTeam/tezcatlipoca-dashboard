# run-37e8b5d5 — sliver-practice-4box / destroy (succeeded, rc=0, 2026-11-12 10:40)

**One line:** Clean full teardown of a 4-box sliver range: 7 resources destroyed, 5 templates deliberately kept for the competition's next run.

## Facts
- engine `main @ 3264519`; run.log 4 KB; no `comp/` copy.
- Pre-stop avoided graceful-shutdown hangs on 4 boxes (`team1-dc01/win01/web01/db01`, vmids 1850/1851/1853…).
- Destroyed 7: 4 `team_box`, `engine quotient-engine`, bridges `vmbr165`, `vmbrR7689bcd6`.
- Kept (same competition, next run): `golden-win01 2851`, `golden-db01 2853`, `golden-web01 2852`, `engine-template 2840`, `golden-dc01 2850`.
- Exit: `estate clean for this ownership set` → `[dashboard] succeeded rc=0`.

## What happened
The destroy walked the recorded estate, skipped the graceful-shutdown path for every box, and left the golden/engine templates in place — the intended `--keep-templates` behaviour.

## Findings
- [engine] Positive control for teardown and for template retention; nothing to fix here.
- [engine] The output scopes its success honestly — `estate clean for this ownership set` — which is the phrase that becomes misleading in runs where other runs' templates survive (run-387a1ee8).
- [engine] `Pre-stopped … graceful-shutdown hang avoided` is a real workaround baked into teardown; it works but signals that box shutdown is unreliable enough to need a pre-stop every time.

## Loose ends
none

# run-e3600ee0 — snap-trial / verify (succeeded, rc=0, 2026-11-13 14:37)

**One line:** The only fully PASSING verify in the estate: 2 pins registered, loop advancing, misconfig verified on every team.

## Facts
- engine `prep-snapshot @ 850ae5b`; run.log 2 KB; acts on run-147f9f88's workspace.
- Summary: `logins PASS`, `services PASS UP`, **`pins_registered PASS 2 pinned checks`**, `isolation PASS`, `misconfig PASS verifiable configs present on every team`, `round_loop PASS loop advancing`, `portal SKIP` (comp runs no portal), `injects SKIP` (comp ships no injects) → `RESULT` not FAIL.

## What happened
The one verify on a live, armed, single-box range with no portal and no injects — and everything passed. It sits between a start (14:35) and two destroys (14:40).

## Findings
- [engine] Positive control for verify: `pins_registered PASS 2 pinned checks` and `misconfig PASS` on every team is what a healthy range looks like. Every other verify in the estate fails on a pin, a portal, or a held loop.
- [engine] The difference from the tiny-linux failures is that this range was **armed** (loop advancing) — confirming the hypothesis that `round_loop PASS engine paused` is the reason pins appear unregistered on held ranges.
- [comp:snap-trial] A one-box competition with no portal and no injects passes cleanly; the failing verifies are on comps with a portal or an unregistered pin, i.e. more moving parts.

## Loose ends
none

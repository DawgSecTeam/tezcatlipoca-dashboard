# run-4e3e4dc5 — cde-2026 / destroy (succeeded, rc=0, 2026-11-24 01:44)

**One line:** The largest teardown in the estate (17 resources incl. 4 goldens) succeeded — and left two older `engine-template` generations plus 4 goldens of the same competition in place.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 5 KB.
- Destroyed 17: 4 team boxes (`157-*`), goldens `golden-ad01/ftp01/web01/db01`, `quotient-engine`, `engine_template`, bridges `vmbr156/157/vmbrRaff5baca`.
- Not touched, `same competition, DIFFERENT run`: `golden-db01 1431`, `engine-template 1418`, `golden-ad01 1428`, `engine-template 2546`, `golden-web01 1430`, `golden-ftp01 1429`.
- Exit: `estate clean for this ownership set` → rc=0.

## What happened
The destroy walked its own ownership set correctly, including the goldens it had converted, and then explicitly declined to touch six VMs of the same competition from two other runs — including **two** engine-template generations (1418 and 2546).

## Findings
- [engine] Template accumulation measured directly: after this run cde-2026 still holds goldens 1428-1431 and engine templates 1418/2546 from other attempts. `same competition, DIFFERENT run — not touched` is the right safety default and the reason there is no reaper.
- [engine] This run *does* destroy the goldens it owns (`golden golden-*`) — so "auto-reclaim throws away templates it built" (known-issues) and "deploy keeps them" are both true depending on the path; the distinction is ownership, not the destroy verb.
- [engine] `estate clean for this ownership set` is accurate and deliberately narrow; on a shared node it reads as "node clean" to an operator. The word "estate" now has two meanings.

## Loose ends
Whether 1418/2546 correspond to still-live attempts or pure orphans (the pgrep/lock checks are gone by now).

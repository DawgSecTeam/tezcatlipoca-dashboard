# run-6cb883f7 — snap-trial-c2 / destroy (succeeded, rc=0, 2026-11-23 23:04)

**One line:** A one-box destroy that recorded `NO INTERACTION (6 pass / 4 fail / 2 n/a)`, captured red's verdict, and skipped a scrim-one-light VM by tag.

## Facts
- engine `prep-snapshot @ 1fa29da`; run.log 3 KB.
- `Verdict: NO INTERACTION (6 pass / 4 fail / 2 n/a)`; `Archived: ~/.tezcatlipoca/automated-tests/comp/run-79d9e5cd-run3`.
- `red01: capturing tlaloc's verdict on 10.0.0.249` → stopped → destroyed (vmid 3460).
- Tag guard: `Skipping pre-stop of team1-web01 (vmid 1721) — tags 'comp-scrim-one-light;run-166a1729' miss expected ['comp-snap-trial-c2','run-79d9e5cd']`.
- Destroyed 6 incl. `golden golden-web01`, `engine_template`; `estate clean for this ownership set`.

## What happened
A clean teardown of the third snap-trial-c2 attempt, which the harness scored `NO INTERACTION` — the same verdict the A-batch summarizers found for the other two attempts of this range (run-4158775c, run-75f845e6).

## Findings
- [dashboard] Third confirmation that the verdict (`NO INTERACTION`) never reaches the run record: this destroy is `succeeded`, the scrim it tears down was `succeeded`, and the interaction score was 0 (ledger finding 30).
- [engine] Two `n/a` gates appear on a one-box competition (vs 0 n/a on the 8-box CDE runs); the gate table's `n/a` count is a competition-shape artifact that no report explains.
- [engine] Same vmid-overlap guard as elsewhere: scrim-one-light's 1721 sat in snap-trial-c2's pre-stop list.

## Loose ends
none

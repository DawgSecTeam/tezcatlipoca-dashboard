# run-9d0d43cb — scrim-one-light / start (succeeded, rc=0, 2026-11-18 00:54)

**One line:** A clean 2-box scrim-one-light start 24 minutes before run-7b0a0ed4's scrim failed on a model name — 16/16 plants intact, 4 injects anchored.

## Facts
- engine `prep-snapshot @ cceeb9b`; run.log 5 KB; acts on run-4e8b3eca's workspace.
- Wipe: win02/web01/db01 (192.168.153.x) cleaned; `POST-WIPE plant integrity: 16/16`.
- 4 injects created (201s) at T0; `start=200`, `unpause=200`, `tlaloc released on 10.0.0.245` → rc=0.

## What happened
A healthy start whose immediately following scrim (run-7b0a0ed4, 01:00) died on `blue model 'k2-horizon-2047' is not served`. The start proved the range fine; the scrim aborted on a parameter.

## Findings
- [engine] Positive control for start; the pairing is diagnostic — the range was provably good six minutes before the scrim blamed the model.
- [dashboard] The scrim's model-not-served failure is a submit-time validation gap (ledger finding, run-7b0a0ed4): the endpoint's `/v1/models` was queryable the whole time.
- [engine] Same four injects as every scrim-one-light start — the paperwork layer never varies.

## Loose ends
none

# run-57fd7ebe — scrim-one-light / redeploy (failed, rc=1, 2026-11-23 18:04)

**One line:** A rollback failed its fingerprint check on an **iptables rule list** — the red-segment SNAT/FWD rules came back with different contents than at snapshot, so the redeploy refused to arm.

## Facts
- engine `main @ 337e699`; run.log 9 KB.
- The diff lines are enormous iptables rule arrays: `…-A RANGE-RED-SNAT -s 192.168.0.0/16 -d 10.200.0.10/32 -p tcp --dport 8888 -j ACCEPT…` and after-rollback the same chains rebuilt with `RANGE-RED-FWD`/`-N` ordering differences.
- Exit: `ERROR: the rollback did not restore the prepared point (fields above). This range is not a clean start — investigate before arming.` → rc=1.

## What happened
The redeploy snapshotted the engine's iptables state, rolled the boxes back, and compared the rule set. The rule text differs — order and chain-creation placement changed — so the range was declared unclean.

## Findings
- [engine] The fingerprint compares **rule text in order**, and iptables re-adds chains in a different position after a restore (`-N` lines at the end vs the start). This is a volatile representation of an equivalent ruleset — the same false-negative class as `vmgenid` (run-4603207b).
- [engine] The failure prints the whole rule arrays twice (hundreds of tokens per line), burying the one field that changed; a summary of `field: differs (2 rules reordered)` would be actionable.
- [engine] A redeploy that resets the range and then refuses to arm leaves it held and unarmable — an operator needs the `--force`/recreate path named, and it is not.

## Loose ends
Whether the ruleset was semantically identical (likely) — the diff shown is ordering-only, but not provable without normalising.

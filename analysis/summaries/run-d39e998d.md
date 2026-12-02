# run-d39e998d — scrim-one-light / scrim (failed, rc=1, 2026-11-16 19:34)

**One line:** The day-0 seed could not plant a C2 channel on **four** boxes at once — both teams' win02 and db01 (192.168.152.3/.4, 192.168.153.3/.4) — with "full spread proves every transport".

## Facts
- engine `prep-snapshot @ 3216149`; run.log 18 KB.
- Exit: `red_stage.py:238 plant_assume_breach` → `RuntimeError: the day-0 seed did not plant a checked-in C2 channel on 192.168.152.3, 192.168.152.4, 192.168.153.3, 192.168.153.4 — the payloads ran but their callbacks never landed (full spread proves every transport)`.

## What happened
Four boxes across two teams failed identically to call back. The pattern (two box roles × two teams) again points at the C2 listener side, not at four coincident box faults.

## Findings
- [engine] **"full spread proves every transport" is an assertion without evidence** — the log does not list which transports were attempted per box, so the strongest claim in the message is unverifiable.
- [engine] Four boxes failing identically is the signature of a dead listener on red01; every seed-proof failure in the estate (this, run-61bc85bc, run-c1d100d5) would be solved faster by probing the listener first.
- [engine] This range's scrim on the same rev 2 hours later (run-a745a946) planted fine — so the listener recovered, i.e. the seed failure is transient infrastructure, not configuration.

## Loose ends
Whether red01's sliver listener was up at 19:34; the scrim on the same rev later succeeded, which strongly implies it was not.

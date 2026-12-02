# run-8ec19d10 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 22:06)

**One line:** `deploy-all-iocs ended failed with only 5/8 catalog-carrying boxes` — the one IOC failure in the estate that states a count.

## Facts
- engine `main @ 84ce5fa`; run.log 5 KB.
- Exit: `phases/final.py:103` → `RuntimeError: deploy-all-iocs ended failed with only 5/8 catalog-carrying boxes` → rc=1.

## What happened
Three of eight boxes failed to carry the IOC catalog. Unlike its seven siblings (`catalog not fully planted`), this variant prints the ratio — which is exactly the diagnostic the others lack.

## Findings
- [engine] **`with only 5/8 catalog-carrying boxes` is the message the whole cluster should use**: it tells the operator the scale of the failure. The other seven print `catalog not fully planted` with no number, on the same rev family.
- [engine] Still missing: which three boxes, and whether the IOC deploy over the catalog was retried per box.
- [engine] This count is the same quantity the scrim's pre-T0 verify later reports as "N of 8 catalog-carrying boxes" (`run.log:~160` in run-fa766346, ledger finding 29) — one number, two code paths, only one of which names it.

## Loose ends
Whether the 3 missing boxes are the same ones that later fail verify in the following scrims; the workspace `run-4f8dce5f/comp` was reused so the next attempt would inherit the gap.

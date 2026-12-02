# run-fca282ee — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 08:43)

**One line:** The fourth `deploy-all-iocs ended failed — catalog not fully planted` of the day, on the same range as the others.

## Facts
- engine `main @ 6b3ec00`; run.log 5 KB.
- Exit: `phases/final.py:103` → `RuntimeError: deploy-all-iocs ended failed — catalog not fully planted` → rc=1.
- Timing: 08:24 (run-f206355b) failed linux scoring provisioning, 08:43 this, 09:50 the fetch-source probe — phase 7 failing in three different places within 90 minutes.

## What happened
Another IOC-planting failure with no count and no box list.

## Findings
- [engine] **Only one of the eight IOC-planting failures prints a count** (`5/8`, run-8ec19d10); the rest are unquantified. Making the count universal is the single cheapest diagnostic improvement in the estate.
- [engine] Four different phase-7 sub-steps failed on one range in 90 minutes — the range was in a persistent half-built state that every retry re-entered from the top.
- [engine] No retry on a failed IOC deploy within the phase; the operator's only path is another resume.

## Loose ends
none

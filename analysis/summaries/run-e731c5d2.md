# run-e731c5d2 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 09:50)

**One line:** The fifth `fetch-source probe saw nothing from 192.168.127.4` failure — the estate's most repeated single check failure.

## Facts
- engine `main @ 107bb82`; run.log 5 KB.
- Exit: `phases/final.py:103` → `c3rberus_ops._probe_fetch_source` → `RuntimeError: fetch-source probe saw nothing from 192.168.127.4 — script server down? ('')`.
- Occurred 39 minutes after run-4f784bed's `deploy-all-iocs failed` and 5 hours before the last fetch-source failure of the day.

## What happened
Same box, same empty NAT repr. Five runs across five revs fail this probe on `192.168.127.4` (team1 web01) and no run reports what the probe actually requests.

## Findings
- [engine] **A single probe against a single box accounts for 5 of the 32 cde-2026 resume failures**: the probe's target is constant, so the defect is either the box's script server (never started for this range) or the probe's expectation. Nothing in any log distinguishes them.
- [engine] `('')` — the NAT repr is empty in all five; the diagnostic prints a value that is never populated.
- [engine] c3rberus staging's failure modes (8 distinct in the estate) are the single largest cause of unbuildable CDE-2026 ranges.

## Loose ends
Whether 192.168.127.4 ever served the script during a successful phase 7 (some resumes did reach phase 8) — that would prove transient.

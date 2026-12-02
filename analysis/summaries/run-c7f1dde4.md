# run-c7f1dde4 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 02:54)

**One line:** The c3rberus backend never answered on red01 within 1500 s — the estate's longest single wait before a failure.

## Facts
- engine `main @ 235ee17`; run.log 5 KB.
- Exit: `phases/final.py:103` → c3rberus staging → `RuntimeError: the c3rberus backend never answered on red01 within 1500s (check systemctl status c3rberus-backend + logs/uvicorn_*.log)`.

## What happened
A 25-minute wait for c3rberus's backend, ending in a clean timeout with actionable advice (`systemctl status c3rberus-backend`, `logs/uvicorn_*.log`).

## Findings
- [engine] **1500 s of the deploy's wall clock can be consumed by one readiness probe**; a resume that hits this costs half an hour before failing, and nothing polls/backs off in between.
- [engine] The advice is good but points at *files on red01* the operator would need SSH to read; the run could pull the last 50 log lines into `run.log` the way other stages do.
- [engine] This is the earliest c3rberus symptom in the estate (02:54) and the start of the day's failures: backend timeout → bootstrap pip failures → login 401 → build-all-iocs — one component, four modes, all before 10:00.

## Loose ends
Whether the backend was starting at all or crashed on boot is exactly what the named logs would show.

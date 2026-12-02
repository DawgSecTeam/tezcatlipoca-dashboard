# run-cc86fe06 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 21:13)

**One line:** The fourth `fetch-source probe saw nothing from 192.168.127.4 after 6 attempts — script server down? ('')`.

## Facts
- engine `main @ 7c933bf`; run.log 5 KB.
- Exit: `phases/final.py:103` → `c3rberus_ops._probe_fetch_source` → `RuntimeError: fetch-source probe saw nothing from 192.168.127.4 after 6 attempts — script server down? ('')`.

## What happened
Same address, same empty NAT repr, same six attempts as run-3b8beaf3 (two hours earlier) and run-94316d50 (five minutes earlier).

## Findings
- [engine] **Three runs, one box (192.168.127.4), one failure**: the fetch-source probe is deterministic against team1 web01 for this range. The probe is the wrong place to fix it — the box's script server is the constant.
- [engine] The `('')` empty NAT field is unchanged across three revs (5b7d3d5, e84a5ad, 7c933bf...), so the diagnostic gap is not a one-off.
- [engine] c3rberus staging now accounts for: backend timeout, pip/certipy, rust-openssl, login 401, scoreboard inventory, build-all-iocs, deploy-all-iocs, fetch-source — 8 distinct failure modes in one component across the estate.

## Loose ends
What serves the "script" on 192.168.127.4 and why it is down only for resume attempts — never diagnosed by any run.

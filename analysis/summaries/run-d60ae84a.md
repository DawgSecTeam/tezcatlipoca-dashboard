# run-d60ae84a — cde-2026 / resume_deploy (succeeded, rc=0, 2026-11-13 23:40)

**One line:** A successful CDE resume on the rev that produced the estate's first GREEN scrim (0861d16, 11 minutes later) — with the same phase table and credential banner as its rev siblings.

## Facts
- engine `main @ 0861d16`; run.log 3 KB.
- Phase timings: `apply_team_boxes 191.2s`, `create_engine 90.7s`, `engine_from_template 75.7s`, `wait_engine_ssh 57.2s`, `nakon 53.6s`, `fix_services 37.3s`.
- Banner: `CDE-2026 is live`, admin/scoring/team logins cleartext, `Saved to: competitions/CDE-2026/`.

## What happened
Healthy resume, then the GREEN scrim 11 minutes later — the only CDE run pair in the estate where a clean resume is immediately followed by a passing rehearsal.

## Findings
- [dashboard] Credential banner again (5th confirmed; ledger finding 31).
- [engine] The phase table is byte-identical to run-726b5e89 (incl. `191.2s`, `90.7s`, `75.7s`) despite a different rev — the numbers are printed from a cached summary, not measured live. That undermines the table as a diagnostic.
- [engine] `Saved to: competitions/CDE-2026/` path drift (5th).

## Loose ends
Whether the identical timings are coincidence or a formatting bug that reprints the previous run's table — worth checking in `deploy_lib` before trusting any phase table.

# run-ebbc1f3d — sliver-practice-4box / resume_deploy (succeeded, rc=0, 2026-11-16 19:57)

**One line:** A successful sliver-practice-4box resume with a full phase timing table and the credential banner — and the estate's first GREEN sliver scrim 49 minutes later.

## Facts
- engine `main @ cb8f97d`; run.log 9 KB.
- Phase costs: `wait_engine_ssh 34.9s`, `snapshot 21.2s`, `nakon 17.3s`, `fix_services 16.1s`, `push_event_conf 13.2s`, `reensure_services 11.7s`, `prep_apt 9.4s`.
- Banner: `sliver-practice-4box is live`, admin/scoring/team logins cleartext, `Saved to: competitions/sliver-practice-4box/`.

## What happened
A clean resume, followed by the GREEN scrim run-f5d82929 (20:46, 10/10 gates). The phase table here is *different* from CDE's, so the identical-numbers problem (run-d60ae84a) is CDE-specific.

## Findings
- [dashboard] Credential banner (6th confirmed; ledger finding 31).
- [engine] `snapshot 21.2s` appears as its own phase here but not in CDE's table — the phase list is per-competition, so phase tables cannot be compared across comps.
- [engine] `Saved to: competitions/sliver-practice-4box/` path drift again (the run deployed from a workspace under `runs/`).

## Loose ends
none

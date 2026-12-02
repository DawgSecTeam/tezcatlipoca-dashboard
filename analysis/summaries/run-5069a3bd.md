# run-5069a3bd — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 20:54)

**One line:** A resume asked to jump to phase 7 while only phase 0 had completed, and the engine refused with the clearest guard message in the estate.

## Facts
- engine `main @ 200b3d9`; run.log ~700 bytes.
- Command: `--from-phase 7 --teams 2 --scoring-vmid 1278 --team-identifiers 127,128 --engine-mgmt-ip 10.0.0.251`.
- Exit: `ERROR: --from-phase 7 skips phases 1-6, but …/estate-state.json records phase 0 as the last one that completed. … Resume at --from-phase 1 … or pass --force-from-phase` → rc=1.

## What happened
The resume targeted a phase the range never reached. The engine compared the request against the estate document's `run.last_phase` and refused, naming the correct phase to use.

## Findings
- [engine] Positive control for the `--from-phase` consistency guard: the message states the requested phase, the recorded phase, why it is unsafe, and both remedies. This is the template the c3rberus/IOC failures should follow.
- [dashboard] The queue submitted `--from-phase 7` against a `last_phase: 0` range: nothing client-side derives the resume phase from the estate document, so a human/tool guess becomes a failed run instead of being corrected at submit.
- [dashboard] rc=1 with `error` empty (the guard text is in `run.log` only).

## Loose ends
Whether the caller derived "7" from the run's stage display, which would mean the dashboard's stage mapping disagrees with the estate document.

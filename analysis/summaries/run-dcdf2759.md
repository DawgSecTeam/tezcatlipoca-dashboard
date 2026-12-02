# run-dcdf2759 — cde-2026 / redeploy (failed, rc=1, 2026-11-24 04:44)

**One line:** Refused by the host-level scoring-engine lock: `engine-10.0.0.150-3310.lock held by pid 1878969` — another competition targeting the same engine.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 1 KB; target `mode prepared`, 8 of 8 boxes selected, all with `[snapshots: tz-base, tz-ready] [tags: comp-cde-2026, run-4d86028c]`.
- Exit: `ERROR: another deploy on this host already holds the scoring-engine lock (engine-10.0.0.150-3310.lock held by pid 1878969) … Wait for it (find it with pgrep -f 'create-competition|redeploy-competition')` → rc=1.

## What happened
The redeploy was refused before touching anything because a peer process held the *scoring-engine* lock. Four minutes later run-e533561c was refused by the same pid; nine minutes later run-d6ac5630 succeeded after 20 attempts.

## Findings
- [engine] The lock refusal is excellent (names the lock, the pid, the risk, the safe wait command) — and it is the correct call: a nakon push from a peer would wipe this range's staging.
- [engine] But the **same condition is reported as three different outcomes** in 9 minutes: refused (this), refused (run-e533561c), succeeded-after-20-attempts (run-d6ac5630). A retry policy exists in one path (readiness) and not in the other (lock).
- [dashboard] The queue submitted three redeploys of one workspace within 9 minutes; a per-workspace in-flight guard would have collapsed them to one.

## Loose ends
What held the engine lock at 04:44 (pid 1878969) — a peer competition or an orphan from an earlier attempt.

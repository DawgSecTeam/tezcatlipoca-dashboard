# run-e3da2dfb — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 00:22)

**One line:** A resume failed in phase 4 after a tolerated-but-real degradation: golden box 192.168.127.242 (vmid 1430) never became reachable and cloud-init `--wait` exited 255.

## Facts
- engine `main @ b055ea0`; run.log 5 KB.
- `192.168.127.243: cloud-init done (rc=2)`; `WARNING: 192.168.127.242 cloud-init status --wait exited 255`; then `Setting SELinux permissive on 1 Fedora golden box(es)`.
- Degradation ledger: `1 tolerated failure(s) this run — box not reachable within timeout: 192.168.127.242 (vmid 1430)` (recorded in the state document's `degradations`; verify surfaces them).
- `[!] Deploy failed during phase 4 of 'CDE-2026'. Resume with: create-competition.py --competition CDE-2026 --from-phase 4 --yes` then a traceback → rc=1.

## What happened
The deploy continued past an unreachable golden (recording a degradation), then failed later in phase 4 with a separate error.

## Findings
- [engine] **The degradation ledger works and is well signposted** (`[!] N tolerated failure(s)`, recorded in the state document, `verify` surfaces them) — this is the best failure-tolerance mechanism in the estate and is what makes "the range limped on" auditable.
- [engine] But a tolerated unreachable golden is a real defect the deploy chose to continue past, and the *later* phase-4 failure is probably its consequence; nothing links the two.
- [engine] The resume advice (`--from-phase 4`) is auto-generated and correct.

## Loose ends
The actual phase-4 exception (truncated) — whether it names the same box would confirm the causal link.

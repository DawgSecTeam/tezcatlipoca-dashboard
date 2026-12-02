# run-64e33d5e — scrim-one-light / destroy (succeeded, rc=0, 2026-11-17 23:18)

**One line:** The most complete scrim-one-light teardown in the estate (14 resources destroyed, goldens included) which *still* could not touch the 1140/1150-1152 template generation.

## Facts
- engine `prep-snapshot @ 0d29401`; run.log 5 KB.
- Destroyed 14: 6 team boxes (1720-1722, 1730-1732), `golden-win02/web01/db01`, `quotient-engine`, `engine_template`, bridges `vmbr152/153/vmbrR21930c57`.
- Not touched: `golden-db01 1152`, `golden-win02 1150`, `engine-template 1140`, `golden-web01 1151`.
- Exit: `estate clean for this ownership set` → rc=0.

## What happened
Everything this run owned went, including its own goldens and engine template. The four VMs from the earlier generation survived again.

## Findings
- [engine] Ownership-scoped teardown is working exactly as designed and is the *reason* the old generation survives: no path destroys `KEPT_KINDS` of another run except an operator. A `--reclaim-templates` sweep (the README's `reclaimable_templates` idea) exists in the board but no run here exercises it.
- [engine] Comparing with run-37e8b5d5 (goldens kept) and this run (goldens destroyed) shows template retention is not consistent per competition — it depends on the deploy's `--keep-templates`, which the destroy cannot see in its own log.
- [dashboard] The board's `kept_templates` property is the only place this distinction is surfaced; an operator reading run.log sees only "not touched".

## Loose ends
none

# run-bd7100e0 — scrim-one / destroy (succeeded, rc=0, 2026-11-25 03:58)

**One line:** The estate's last run — the final scrim-one teardown, 18 resources destroyed including 6 goldens, completing a 27 GB / 247-run era.

## Facts
- engine `main @ e6187f2`; run.log 5 KB.
- Destroyed 18: 7 team boxes (dc01/win02/web01/mail01/db01/splunk01/fw01), 6 goldens (`golden-dc01/win02/web01/mail01/db01/splunk01`), `quotient-engine`, `engine_template`, bridges `vmbr158/vmbrW158/vmbrR62e2a652`.
- `[estate] ok — destroyed 18`; `estate clean for this ownership set` → rc=0.

## What happened
The last run in the DB (created 03:58) tears down the last scrim-one range completely — goldens and engine template included, unlike the earlier scrim-one destroys that kept them.

## Findings
- [engine] Full teardown including goldens is the correct close-out and the pattern the final archive/cleanup should mirror on the node (other competitions still hold orphans).
- [engine] No `red verdict capture` line appears: this range had no red state to capture (or it was skipped silently) — the last run cannot say what its scrim scored.
- [dashboard] This is run 247 of 247; the estate ends with 208 VMs still on the Proxmox cluster, most stopped, from attempts like these.

## Loose ends
none

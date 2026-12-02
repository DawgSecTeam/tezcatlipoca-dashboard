# run-82d23a2d — scrim-one / destroy (succeeded, rc=0, 2026-11-24 07:34)

**One line:** A scrim-one destroy that lost red's verdict (`/var/lib/tlaloc` already missing), skipped three scrim-one-light VMs by tag, and destroyed 11 resources.

## Facts
- engine `prep-snapshot @ a89c0fa`; run.log 5 KB.
- `WARNING: red verdict capture failed (tar: /var/lib/tlaloc: Cannot open: No such file or directory) — the box still holds it`; then `red01: stopping tlaloc.service` → `[red01] ok — destroyed red01 vmid 1660`.
- Tag guard skipped `1720/1721/1722` (`comp-scrim-one-light;run-166a1729`) as "ANOTHER run".
- Pre-stopped and destroyed 11: 7 team boxes (dc01/win02/web01/mail01/db01/splunk01/fw01), engine, bridges `vmbr158/vmbrW158/vmbrR5e3ed6c6`.

## What happened
The red state directory was gone before capture, so the destroy warned and proceeded to wipe the box anyway — the second instance of this exact pattern (run-4c04214b is the first, six hours later on another rev).

## Findings
- [tlaloc] `/var/lib/tlaloc` missing on red01 at verdict time, **twice** on two different revs: tlaloc's state is being removed (or never written) on scrim-one ranges. If `clean_trails` or a `--keep-range` teardown deletes it, the estate is deleting the evidence it later tries to capture.
- [engine] `red verdict capture failed … — the box still holds it` then destroying the box is a known-bad ordering that persists across revs (394b127 and a89c0fa).
- [engine] The VM 1720-1722 tag collisions are now confirmed from both directions (scrim-one destroys skipping scrim-one-light's boxes and vice versa).

## Loose ends
Whether `/var/lib/tlaloc` was removed by this run's own earlier phases or by another attempt's cleanup — the log starts after the loss.

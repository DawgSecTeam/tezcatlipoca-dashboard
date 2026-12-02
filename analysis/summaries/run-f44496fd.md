# run-f44496fd — scrim-one-light / destroy (succeeded, rc=0, 2026-11-23 16:00)

**One line:** A scrim-one-light destroy that lost red's verdict to `tar: .: file changed as we read it` — a race, not a missing directory.

## Facts
- engine `prep-snapshot @ 7c56103`; run.log 5 KB.
- `WARNING: red verdict capture failed (tar: .: file changed as we read it) — the box still holds it`; then red01 stopped/destroyed (vmid 3460).
- Pre-stopped 6 boxes (1720-1722, 1730-1732) and destroyed them.

## What happened
This is the fourth distinct way a red capture can fail: missing `/var/lib/tlaloc` (×3), unreachable red01 (run-da4006ea), and now a tar race against a live tlaloc writing its journal.

## Findings
- [tlaloc] **Capture races the running agent**: `tar .` on `/var/lib/tlaloc` while `tlaloc.service` is still writing produces `file changed as we read it`. The destroy stops the service *after* capture (`red01: stopping tlaloc.service before teardown` comes after the warning) — the order is backwards for a stable capture.
- [engine] All four capture failure modes end in `WARNING … — the box still holds it` followed by destruction; the warning is honest but the evidence is always lost.
- [engine] Fix is one line: stop the unit, then tar.

## Loose ends
none

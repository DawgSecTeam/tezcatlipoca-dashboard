# run-c50d2dab — cde-2026 / redeploy (failed, rc=1, 2026-11-13 18:13)

**One line:** A `rollback-ready` redeploy refused because the four team2 boxes have no `tz-ready` snapshot — and the message explains exactly why and what to do instead.

## Facts
- engine `main @ 11648da`; run.log 1 KB; acts on run-4f8dce5f's workspace.
- `Mode: rollback-ready`, `4 of 8 box(es) selected`.
- Exit: `ERROR: 4 selected box(es) have no 'tz-ready' snapshot: team2/ad01 1480, team2/ftp01 1481, team2/web01 1482, team2/db01 1483. vmid 1480 … has no tezcatlipoca snapshots. Either this range was deployed before snapshotting was added, or TEZ_PROXMOX_DATASTORE doesn't support snapshots (thick LVM can't; qcow2 on file storage, ZFS, LVM-thin and Ceph can). Use --mode reconfigure … or --mode rebuild …` → rc=1.

## What happened
Team2's boxes were built without snapshots (older deploy or a non-snapshot datastore), so the snapshot-dependent mode is unavailable for them while team1's are fine.

## Findings
- [engine] **Mixed snapshot state across one range's boxes** — team2 has none, team1 evidently does (only the 4 team2 boxes are listed). That should be impossible from one deploy and points at an earlier partial rebuild.
- [engine] The refusal text is among the best (cause, storage explanation, two alternative modes) — but it does not say which datastore the boxes are on, which is the fact needed to choose.
- [engine] The three redeploy modes (`rollback-ready`, `reconfigure`, `rebuild`) have very different costs and the run page offers no hint which will work; the log is the first place an operator learns.

## Loose ends
Which of the two causes (pre-snapshot deploy vs thick LVM) applies — `storage` is not printed per box.

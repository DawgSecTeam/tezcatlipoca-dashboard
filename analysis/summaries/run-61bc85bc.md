# run-61bc85bc — sliver-practice-4box / resume_deploy (failed, rc=1, 2026-11-12 11:40)

**One line:** The day-0 seed failed its own proof: payloads ran on three boxes but their C2 callbacks never landed on any transport.

## Facts
- engine `main @ 3264519`; run.log 5 KB.
- Exit: `phases/final.py:103` → seed staging → `RuntimeError: the day-0 seed did not plant a checked-in C2 channel on 192.168.165.2, 192.168.165.3, 192.168.165.4 — the payloads ran but their callbacks never landed (full spread proves every transport)`.
- Immediately preceded in time by the failed scrim run-55484d0c on the same competition (11:39), which died on a missing `credentials.txt` in another workspace.

## What happened
The seed executed but none of the callback transports (the "full spread") produced a check-in from any of the three boxes, so the deploy refused to call the range armed.

## Findings
- [engine] The guard is correct and the message is unusually precise ("full spread proves every transport") — the same quality as the `--from-phase` guard.
- [engine] But it gives no transport list and no per-box attempt count; "every transport" is asserted, not shown. Knowing whether DNS/HTTP/SMB were each tried would separate a network fault from a payload fault.
- [comp:sliver-practice-4box] Three boxes all failing in the same way points at the C2 listener side (red01/sliver) rather than three coincident box faults — the run does not check the listener before blaming the boxes.

## Loose ends
Whether the C2 listener on red01 was up at seed time (the deploy's `c2` stage output is not in this log).

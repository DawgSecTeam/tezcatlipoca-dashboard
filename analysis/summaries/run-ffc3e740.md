# run-ffc3e740 — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 20:33)

**One line:** The second vmid-collision refusal of the evening (after run-885700eb at 20:29): thirteen vmids and two bridges held by another worktree, including `engine template 1140` and goldens 1150-1152.

## Facts
- engine `main @ 200b3d9`; run.log 1 KB.
- Preflight passed (`3 box template(s) carry a cloud-init drive`, `all 4 box template(s) resolve; engine base image vmid 955 present`) and then the collision refused: `engine template 1140`, goldens `1150/1151/1152`, team vmids `1470-1473`, `1480-1483`, bridges `vmbr127/128`, with the "ANOTHER worktree's run of the same competition ID" note.

## What happened
Four minutes after an identical refusal, the queue tried again with the same parameters and got the same answer.

## Findings
- [engine] **The colliding vmids 1140/1150-1152 are the exact template generation that scrim-one-light leaves behind after every destroy** (`same competition, DIFFERENT run — not touched`). So another competition's abandoned templates block cde-2026's next deploy — the strongest case in the estate for a template reaper.
- [engine] The refusal text is the model (vmid list, `+150` rule, remedy, prohibition).
- [dashboard] Two identical refusals four minutes apart: no de-duplication of failed submissions, and no preflight at submit.

## Loose ends
Which worktree owned 1140-1152 on 2026-11-13 (before scrim-one-light's 3440 generation existed, so likely an early CDE-2026 attempt — meaning CDE blocked itself).

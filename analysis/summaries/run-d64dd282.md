# run-d64dd282 — sliver-practice-4box / scrim (failed, rc=1, 2026-11-12 10:42)

**One line:** A 45-minute scrim that never reached the event: its staged deploy spent 55 min building the range, then aborted in phase 7 because sliver's day-0 implants produced no callbacks on three boxes.

## Facts
- engine `main` @ `3264519747e3`; node `proxmox`, endpoint `https://10.0.0.150:8006`; 1 team (165); `scoring_vmid=2700`; mgmt 10.0.0.253; `--duration-min 45 --cycle-timeout 1500 --keep-templates`.
- DB: created 10:42:09 → ended 11:36:47 = **3277 s**; rc=1; stage empty.
- Deploy reached 7/8; c2 stage (`deploy.log:144-152`): sliver install ok on 10.0.0.199, 30 frozen payloads over 5 transport ports, `tlaloc : seed manifest proves 4 box(es) planted`.
- Exit path (`run.log:19` and `run.log:42-52`): `[!] Deploy failed during phase 7 of 'sliver-practice-4box'` … `RuntimeError: the day-0 seed did not plant a checked-in C2 channel on 192.168.165.2, 192.168.165.3, 192.168.165.4 — the payloads ran but their callbacks never landed (full spread proves every transport)` … `[dashboard] failed rc=1`.
- Estate at exit: 5 resources (engine_template + 4 goldens), `last_phase=6`, `teardown_steps=0` — left on the node.
- The NO INTERACTION verdict in this dir is **not this run's**: set `run-c0f795c7`, `test.json.created_by` = run-55484d0c (worktree `.../run-55484d0c/engine`, rev 3264519), created 11:39:34, 2 min after this run failed; that scrim aborted immediately on `FileNotFoundError: .../run-d64dd282/comp/credentials.txt` (`run-55484d0c/run.log:22`).
- Verdict in the set: NO INTERACTION, 2+/7-/2 n/a, generated **2026-11-15 17:19** "from 0 red events" — takedowns 0, tactics 0, footholds 0, restore_reactions 0, blue cycles 0 of 0, restorations 0, notebook 0, max_simultaneous_down n/a, injects n/a (comp ships none); `test.json agents {red: false, blue: false}`, `duration_sec: null`.
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-12/run-d64dd282/`; paths below are run-relative.

## What happened
The scrim wrapper ran a full deploy first. Sliver built and froze its payload matrix, and the seed manifest reported all four boxes planted; the C2 check that follows found no checked-in channel on 192.168.165.2/.3/.4 (dc01, win01, web01) and refused to continue, so the deploy stopped at phase 7 after 55 minutes and the 45-minute event never began. Two minutes later run-55484d0c attached `--skip-deploy` to the same workspace, found no `credentials.txt` because the deploy never reached phase 8, and died at `scrim/core.py:88`. Three days later an evidence collection re-scored the aborted scrim dir and wrote a NO INTERACTION verdict from zero events.

## Findings
- [tlaloc] The seed writes "proves 4 box(es) planted" and then, in the same stage, raises that callbacks never landed on three of the four boxes — the manifest is recorded before callback verification, so the run's own evidence contradicts itself (`deploy.log:152` vs `deploy.log:243`; `red/tlaloc_ops.py:737`).
- [engine] The C2 callback check is fatal to the whole deploy by design, but there is no retry/fallback: one failed beacon spread costs 55 min and leaves 5 resources behind (engine_template + 4 goldens, `estate-state.json` resources, `teardown_steps: 0`).
- [engine] A `--skip-deploy` scrim on a failed range crashes on `credentials.txt` instead of refusing with "range not deployed": `scrim/core.py:88` does `(Path(comp)/"credentials.txt").read_text()` with no preflight (`run-55484d0c/run.log:22`); the error is a bare `FileNotFoundError`.
- [harness] The aborted scrim still produced a verdict: `INTERACTION.md` in `run-c0f795c7` was generated 2026-11-15 17:19 from 0 red events and reports NO INTERACTION with 7 failed gates while `test.json` says both agents absent and `duration_sec` null — a score computed against no data.
- [comp:sliver-practice-4box] `red.c2_implant_spread full` was set, and the engine's own error states "full spread proves every transport", so the missing callbacks are not a transport-coverage problem (`Compfile` + `deploy.log:151-152`).

## Loose ends
- Why the callbacks failed on .2/.3/.4 (dc01, win01, web01) while db01 (.6) is not named in the failure: no per-box payload log survives in the run dir (deploy.log ends at the raise).
- Whether the later auto-reclaim (none recorded here) ever cleaned the 5 resources; the range was destroyed by run-6df41139 on 11-15 (`params.comp_dir .../run-d64dd282/comp`).

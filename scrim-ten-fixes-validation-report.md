# The ten remaining scrim issues — fixed, and what the live run proved

Branch `fix/scrim-core-2h` (engine), commits `6d0d769`, `67b5d5f`, `95edecd`, `a1b405f`,
`2cf45f0`; dashboard `main` `1fa774c`. Clean checkouts: engine **1488 passed / 1 skipped**,
tlaloc suite green.

Live validation: **run-166a1729-run4** (30 min, 2 teams, `qwen3.8-flash-next`,
`--blue-concurrency 2`), sealed — `INTERACTION.md`, `RED-TEAM.md`, `REPORT.md` in
`runs/run-84f36292/comp/.automated-tests/run-166a1729-run4/`.

## The ten, one line each

| # | Issue (from `flash-next-30min-run-and-remaining-issues.md`) | Root cause found | Fix | Live proof |
|---|---|---|---|---|
| 1 | Blue agent could read the whole estate — a cycle read other runs' `proxmox` keys and logged into the engine with one | no containment: an agent-authored shell ran as the operator | bwrap per cycle: data root, `~/.ssh`, red state masked, workdir bound back, key copied into the workdir; no bwrap = refusal (`scrim/blue_agent.py`) | cycles ran as `/usr/bin/bwrap … --tmpfs /home/hna/tez-dashboard-data … -- opencode run`; team2 reached only its own workdir and its own key |
| 2 | Another session's destroy erased a range 20 min into its event | manual scrims leave no dashboard run for the live-run check | workspace flock is the authority: teardown refuses naming the holder; the dashboard refuses the same submit one step earlier (`destroy-competition.py`, `scrim/lock_ops.py`, `dashboard/runner.py`) | both layers refused live, naming pid 4176192 mid-event |
| 3 | Capture crashed when the engine died, leaving a mid-event file that looked like a verdict | `_team_tid` raised inside the capture loop | per-team guards + `capture_incomplete` in the dump; report renders **INCOMPLETE — engine unreachable at capture**; `event_run` never dies at capture | unit-tested (`test_capture_incomplete.py`); this run's capture was clean and scored |
| 4 | Red re-planted a family it had already replaced — 8× in 10 minutes, every attempt ok | a re-plant added a new instance but kept the dead key, so the key kept bidding | `world._retire_family`: a re-plant retires the dead instance it replaced; the re-plant candidate decays `-15×fails`, drops at 2 | 12 persist actions in 30 min, none repeated on a replaced key; no persist loop in red's decision stream |
| 5 | Evictions measured 0 against five real ones | the metric read a `health_check` summary the current loop never emits | counted from red's own `artifact_dead`, deduped by instance (`scrim_report/red_side.py`) | no evictions occurred this run (0 dead artifacts, blue LOG 0), so the 0 is a real 0 — unit tests cover the counting |
| 6 | Red's report was recorded absent though red wrote it | fixed 90 s wait vs a 600 s cycle | wait is `max(90, cap+120)` (`scrim/red_link.py`) | `RED-TEAM.md` present, 104,600 bytes, generated at T+30 |
| 7 | Session count needed a flag per submit (and a dashboard restart to forward it) | no standing config | `TEZ_BLUE_CONCURRENCY` from the worktree `.env` sizes the gate; dashboard forwards per-run (`scrim/cli.py`, `dashboard/runner.py`) | 2 concurrent sessions ran; env path unit-tested |
| 8 | Manual runs stalled on missing `.env`/key/`vendor/nakon` | four prerequisites assembled by hand each time | `tools/scrim-run.py`: cuts the worktree, installs all four, resolves ref→commit, prints what it used, execs the driver | cut `/home/hna/tez-dashboard-data/runs/manual-20261202-041004/engine` and ran the whole 30-min event |
| 9 | Deploys refused on allocation clashes with no way out | refusals named the clash, not a free value | refusal names a free team block and a free engine-band address; template reuse line states the rebuild cost of ref drift (`infra/collisions.py`) | unit-tested (`tests/infra`) |
| 10 | Concurrency risk was a warning only | a node-shared event is exactly what must not run on a shared node | another running range is a refusal for an event; `TEZ_ALLOW_COTENANT=1` is the deliberate override (`scrim/staging.py`) | refusal fired live naming `run-4a19534d` and `run-e0309a7d`; override used deliberately for validation |

## Two defects the validation itself surfaced (both fixed)

- **ssh inside bwrap.** bwrap's user namespace presents host root-owned files as `nobody`, so
  ssh refused its own config (`Bad owner or permissions on /etc/ssh/ssh_config.d/…`) and every
  `mybox`/`scorch` login failed — run-…-run3 lost all four cycles to it; run-…-run4's blue
  worked around it itself (`ssh -F /dev/null` in its notebook). Fixed in `a1b405f`: `--uid 0
  --gid 0` plus an `/etc/ssh` overlay the sandbox owns. Verified by running the real kit's
  `./mybox web01` from inside that sandbox against the live range: `team1-web01`, nginx active.
- **Shared-branch collision.** The engine checkout is shared with a concurrent session; my
  commit of `render.py` and their `9820bff` crossed, leaving five of their tests failing on
  my head. Resolved by taking the branch's own `render.py` (`2cf45f0`); the full suite is green
  on a clean checkout. Worth noting: committing from a shared worktree needs a `git status`
  re-read of every file's authorship.

## What the run measured (and what it did not)

- Interaction score 6, 4 gates failed; blue completed **one of six** cycles (team1 T+0, rc=0,
  5.5 min) and restored 4 services in it; both injects submitted and accepted.
- The other five cycles hit the 600 s cap while re-orienting (re-reading the workdir, re-running
  `scorch`). That is agent behaviour, not a harness defect — but it is why the run is NOT a
  competition-quality measurement, and why `restore_reactions 0 < 3` failed.
- **Not validated live:** the eviction metric's counting (no eviction happened) and the
  re-plant retirement (no dead artifact). Both are covered by tests that fail without the fix.
- `run-166a1729-run4` was sealed with `--author lead`; `REPORT.md` judgement sections are authored.

## Range state

`range-72d50bb6b3bfa4d6` had been stopped by the other session's activity; it was reformatted
with a prepared reset (`run-26f21263`) and is live again with its `tz-ready` snapshot
(`--keep-range`). The co-tenant `run-4a19534d` is still running on the same node.

# flash-next 30-minute run — result, and the issues that remain

_Run `run-166a1729` (engine `fix/scrim-core-2h` @ `78512ca`), 30-minute event on a freshly
rebuilt scrim-one-light range (deploy `run-84f36292`, 77 min, kept templates rebuilt on
hash drift), blue on **qwen3.8-flash-next** with `--blue-concurrency 2`, red on tlaloc +
k2. T0 21:32:50, capture 22:04, rc=0, range kept live._

**Machine verdict: NOT READY — interaction score 17, gates 11 pass / 1 fail.**
The single failure is red's `restore_reactions 1 < 3`. Everything blue passed:

| gate | value | threshold | |
|---|---|---|---|
| blue cycles rc=0 | 4 | ≥2 | PASS |
| blue restorations | 8 | ≥2 | PASS |
| blue injects | 2 | ≥1 | PASS |
| blue notebook entries | 37 | ≥10 | PASS |
| blue timeouts | 1 | ≤2 | PASS |
| red takedowns / tactics / footholds | 6 / 8 / 2 | — | PASS |
| red stalls | 0 | ==0 | PASS |
| red actions | **34 ok / 2 failed** | — | — |

Final scoreboard: team2 **5 up / 0 down**, team1 **4 up / 1 down**.

## flash-next vs k2 on the same comp

| | k2 rounds (120 min) | k2 final round (120 min) | **flash-next (30 min)** |
|---|---|---|---|
| clean blue cycles | 6 / 2 | 2 | **4** (in 23% of the time) |
| blue restorations | 4 / 4 | 20 | **8** |
| notebook entries | 25 / 8 | 16 | **37** |
| blue timeouts | 5 / 7 | 7 | **1** |
| blue-caused gate fails | 1 / 4 | 1 | **0** |
| evictions logged by blue | 0 | 0 | **5** (first time) |

**Concurrency verified live**: two `opencode run -m litellm/qwen3.8-flash-next` processes at
once, one per team, and no "teams share … serialises" warning — the new
`--blue-concurrency` gate admitted both. Both teams completed cycles (team2 T+5, T+13; team1
T+10, T+20).

**The fixes from last night held.** Lockout asked only for `lead/records/audit` on the
Windows boxes (never Administrator), failed once per box, then stopped — exactly the
new rule. Red's whole failure list for 30 minutes is those two lockouts (34 ok / 2 failed,
vs 36–37 failures before the fix). Blue used the new eviction rule for real: it removed a
firewall block rule and 11 scheduled tasks on win02, 7 rogue systemd units, 6
`chattr +i` cron watchdogs, a rogue sshd on :2222, and fixed `/etc/sudoers.d` (0777 →
0750, removed `zz-writable`).

## Issues that remain

**1. Red still repeats a successful action instead of reacting (the one failing gate).**
After its six takedowns (T+5–T+9) red cycled `persist:192.168.152.3:scheduled_task` **eight
times in ten minutes** (02:50–03:00). Every one succeeded, so neither the failure guard nor
the "box says never" marker fires, and no scored service gets re-killed — hence
`restore_reactions 1` against blue's eight restores. This is the same "no did-I-already-do-this
awareness" class as `rotate_credlist`, now on the success side. Fix: a standing-artifact check
in `candidates()` (a family already planted on the box should not be re-bid), plus a
re-kill-after-restore candidate that scores the restored service higher than a new plant.

**2. Eviction is self-reported, not measured.** Blue logged 5 `EVICTED:` lines; red's own
health checks saw **0** evictions. The gate counts blue's claim, so a team can score
evictions it did not achieve. Fix: have red re-check a foothold's artifacts after a blue
restore and record the loss, so the gate reads a measured number.

**3. Red's narrative is missing from a clean run.** `RED-TEAM.md` is a stub: "none appeared
within 90s of the event ending … the `sudo -n cp` staging chain produced no report-*.md".
tlaloc writes its report when its own clock ends (or on `event_end`), and a 600 s cycle can
run past that; the collector gives up after 90 s. Fix: signal the loop to end and wait
`cycle_timeout + margin` for the report, or have the loop flush a report on SIGTERM.

**4. Blue agents are not contained on the ops host.** In the run the other session destroyed
(run-c5625d98-run11) team1's agent, while its jumphost failed, ran shell on the dashboard host
and read **other runs' `proxmox` keys** (`/home/hna/tez-dashboard-data/runs/run-425e6b8d/engine/proxmox`,
`run-5644b571/...`), then authenticated to the engine host with one. Nothing sandboxes the blue
workdir. Fix: run each `opencode` cycle inside a mount namespace/bwrap limited to its workdir
(or a container), and never leave estate keys readable under the data dir.

**5. A live range can be destroyed by another session mid-event.** At 16:00 while my first
flash-next run was live, another session submitted `destroy` (`run-f44496fd`) and deleted all
8 VMs; capture then died with `/api/teams is not JSON: ''` and the run ended with only a
mid-event interim verdict. A *dashboard* scrim blocks this via the queue's live-run check, but
a directly-run scrim is invisible to it. Fix: take the same scrim lock/registry entry the
queue uses (lock_ops exists), or register the manual run so destroy refuses.

**6. Capture fails hard when the engine dies.** `stage_capture` lets a
`ValueError: /api/teams is not JSON` abort the whole run — no final verdict, no teardown.
The 16:00 interim `INTERACTION.md` stayed in the folder as if it were the result. Fix: treat
capture as best-effort per target, mark the verdict `interim`/`incomplete`, and still finish.

**7. The concurrency flag needs a dashboard restart.** `dashboard/runner.py` now forwards
`--blue-concurrency`, but the running service holds the old module (no user DBus in this shell
to restart it). Until it is restarted, dashboard-submitted scrims silently serialise again.

**8. Manual runs need four things the dashboard does implicitly** — worktree, `.env`,
`proxmox` key, `vendor/nakon` symlink to `TEZ_NAKON_PATH`. Missing the key aborted two runs
(fire test read `is-active` as empty because ssh failed); missing nakon aborted a third at
`FileNotFoundError: 'vendor/nakon'`. Fix: one `scrim-run.py` helper that cuts the worktree and
installs all four, and document it.

**9. Estate allocation is tight and not discoverable up front.** A fresh deploy defaulted to
team block 1210+/IP 10.0.0.252 and was refused twice — 1210/1212 are workshop VMs and .252 is
the co-tenant `tiny-linux` engine. Working values were the old block (`team_identifiers
152,153`, engine mgmt `10.0.0.254`). Also, deploying from a different ref rebuilds all goldens
(hash drift): 77 minutes vs ~25 on a matching ref.

**10. The node is shared with a long-lived co-tenant range.** `tiny-linux` (`run-e0309a7d`,
healthy, 3 guests) has been on this node for days and every scrim warns that its
deploys/teardowns can bounce node networking. It has now been implicated once (not proven) in
range flapping.

## State left behind

Range `range-72d50bb6b3bfa4d6` (deploy `run-84f36292`) is **live and kept** with its tz-ready
prepared snapshot; evidence in
`tez-dashboard-data/runs/run-84f36292/comp/.automated-tests/run-166a1729/`. The
`fix/scrim-core-2h` branch is pushed and unmerged (3 commits).

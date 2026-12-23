# Round 1 — 2-hour red/blue scrim, blue on k2 only: the snapshot loop held for a full event; red's decision layer is now the weak link

_Night of 2026-11-18 (ET). Competition **scrim-one-light** (Meridian Health regional
clinic, 3 boxes × 2 teams, difficulty 4), 120-minute event. Blue agents ran on
**k2 only** — `qwen3.8-flash-next` was down at pre-flight (a 60 s probe hung with no
response while `k2` answered in ~0.5 s). Red is the tlaloc campaign with the clef
decision layer. Range `range-4a0a3d1f` (deploy `run-4e8b3eca`), engine ref
`prep-snapshot` @ `7c56103`, started from a prepared-snapshot rollback
(`run-3cd6a4f4`, empty equivalence diff)._

_Run: **`run-9add3df5`** (succeeded, rc=0). Evidence:
`tez-dashboard-data/runs/run-4e8b3eca/comp/.automated-tests/run-c5625d98-run4/`._

**Machine verdict: NOT READY — interaction score 11, gates 9 pass / 3 fail.**
(Fails: red `restore_reactions` 0 < 3, red `stalls` 1 > 0, blue `timeouts` 5 > 2.)
Previous 10-min rounds on this range: score 2 (run3), 4 (run2) — this is the first
2-hour event on the kept range and the highest interaction score it has produced.

## Configuration

| field | value |
|---|---|
| action | scrim, `--skip-deploy --keep-range` (round on the prepared range) |
| teams | 2 (team1 subnet 152, team2 subnet 153) |
| boxes | win02 (Windows, IIS FTP), web01 (Debian, nginx), db01 (Debian, MariaDB) |
| duration | 120 min, T0 **05:44:26** → window end 07:44:26 |
| blue | **k2** for both teams via `https://litellm.dawgsec.com/v1` (model group `k2` → local `k2-horizon-7b`, 8.99 B Q6_K); cycles serialised on one shared endpoint lock |
| blue cycle cap | 900 s (`--cycle-timeout 900`) |
| red | tlaloc (deterministic ladder + clef-flash decisions); `red.c2_implant_spread full` |
| watchdog | off — a pure agent test, matching the range's recent rounds |

## Timeline

| phase | at (ET) |
|---|---|
| submitted | 05:35:12 |
| interim verify (post-reset, pre-staging) | 05:35 — FAIL on `pins_registered` + `misconfig`: expected, the engine was rolled back to its pre-seed point |
| blue workdirs staged (blue-kit + quetzalcoatl) | 05:37 |
| red staging: implants re-deployed, trail wipe 6/6, post-wipe plant integrity 16/16, engine re-seed, injects re-anchored | 05:37–05:44 (7 min, unscored) |
| **authoritative pre-T0 verify** | **PASS** — every gate green (pins 5/5, misconfig, injects, plant coverage 6/6, red identity + reach, round loop) |
| **T0** | **05:44:26** |
| capture | 07:44:05 |
| teardown (range kept) | 07:44:05 — run ended 07:44:42, rc=0 |

## What red did

**The opening (T+0 → T+10) was a full assume-breach sweep.** Credential spray
landed Administrator on both Windows boxes and `medic` on all four Debian boxes;
escalation proved SYSTEM on win02 (one-shot scheduled tasks) and root on every
Debian box; the full C2 matrix checked in — **30/30 channels** across 6 boxes ×
5 transports (mtls/http/https/dns/wg, db01's mtls and wg included); 19 artifacts
planted (all live at capture); persistence in every family on every box
(scheduled tasks, systemd sleepers, `chattr +i` immutability, WMI event
consumers, Run keys, Active Setup, IFEO, startup folders). All six scored
services were down by T+10 (team2 at T+0, team1 at T+0/T+5/T+10) via
`stop_rename_config`: binary moved to `*.tlaloc-off`, config broken with a
`tlaloc_config_break` marker, service masked/disabled. Plus: `block_port`
firewall rules on both win02s (netsh, inbound port 21) and one ROE-window
lockout of win02-152's Administrator (tagged unrecoverable).

**Then the decision layer fell over.** From cycle 4 (T+13) to cycle 38 (T+118),
`next_effect` resolved to `rotate_credlist` on the two Windows boxes almost
every cycle — and **all 33 attempts failed**: `lead does not exist on
192.168.152.3 (The user name could not be found)`, then the precondition
"already failed twice — inspect the box" repeating for 100 minutes. The
deterministic policy kept re-selecting the failing action and the clef layer
never once overrode it. The only other post-burst action was the one lockout at
T+22. Net: **24 ok / 36 failed actions, restore-reactions 0, one 49-minute stall
(T+14 → T+63)**.

Red's *planted* persistence kept working without any new decisions: win02-ftp
went back down after each blue restore (firewall rule + the 15-minute SYSTEM
scheduled tasks), and db01-sql stayed down all event (renamed `mariadbd`,
broken `my.cnf`, masked unit). So the scoreboard pressure was real even while
the decision loop was dead.

Two red-side defects surfaced:

| defect | evidence |
|---|---|
| `rotate_credlist` targets an account that does not exist on Windows boxes, and the policy retries it for 105 min instead of rotating to another effect | 33/33 failed actions, `RED-TEAM.md` CLEF decision log (cycles 4–38) |
| `timestomp` persist fails on both Windows boxes: "The command line is too long" | cycle actions 10:40:12Z / 10:42:25Z |

## What blue did (k2)

Twelve cycles total — six per team: **6 rc=0, 5 at the 900 s cap, 1 cut by the
event window**. The cap-timeouts were all "working when the clock cut it"
partial logs show mid-investigation, not idle hangs.

**team 1** (cycles T+0, T+8, T+27✕, T+57✕, T+82, T+104):
- T+2: restored win02-ftp (`sc start ftpsvc` + Automatic startup) — held until T+16.
- T+8 cycle (ran T+20–T+26 behind the shared lock): found the web01-http root
  cause — attacker had renamed `/usr/sbin/nginx` → `nginx.tlaloc-off` and
  appended `tlaloc_config_break` to `nginx.conf`; fixed with `apt-get install
  --reinstall nginx` + config restore from the `.tlaloc-bak` backup. Pin UP from T+26.
- db01-sql: left to the box-local watchdog (blue-kit `watchdawg`) — the agent
  logged it as "watchdog fixed it" and spent its own cycles on the hunt.
- Injects #2, #3, #4 written and submitted (confirmed via `/api/injects`).
- Missed inject #1 — the log shows the agent believed it was "due ~T+80"; the
  window actually closed T+35.

**team 2** (cycles T+5✕, T+20✕, T+42, T+67✕, T+97, T+116✕-window):
- T+9: restored win02-ftp — held until T+10 (the netsh firewall block, not the
  service, is what the engine vantage saw).
- T+10: web01-http back UP (8 min down total — best pin of the run).
- **Best diagnosis of the run**: "win02 ftpsvc RUNNING but bound to IPv6 `::`
  only → engine IPv4 refused → win02-ftp DOWN" — the agent found the real
  reason the FTP pin would not stay green and planned the rebind to
  `0.0.0.0:21`. It never got the cycle to do it.
- T+97: db01-sql root cause found — attacker-appended `tlaloc_config_break`
  lines in `/etc/mysql/my.cnf` → mariadb FAILED (the box watchdog cannot fix a
  FAILED unit); fix planned (strip lines, `reset-failed`, start) — but the pin
  was still DOWN at capture.
- Inject #1 (Code Silver IR plan + baseline) written to `submissions/sub-1.md`,
  but the submit landed 51 s after the window closed (11:19:26Z) and was
  rejected.

**Availability at the engine vantage (scoreboard, 110 snapshots):**

| pin | team1 | team2 |
|---|---|---|
| win02-ftp | DOWN 103 min (UP T+3→T+16) | DOWN 115 min (UP T+9→T+10) |
| web01-http | DOWN 20 min (UP T+26) | DOWN 8 min (UP T+10) |
| db01-sql | DOWN 108 min (never restored) | DOWN 116 min (never restored) |
| db01-ssh, web01-ssh | UP all event | UP all event |

Final: both teams **3 up / 2 down**. Four explicit blue_restore events seen by
red (T+5, T+9 win02-ftp; T+14, T+30 web01-http); **0 evictions** — red's
footholds (6, all still live at capture) were never touched.

## The three failing gates, honestly

- **blue `timeouts` 5 > 2** — calibration, not capability. k2's thorough
  one-change-per-cycle style routinely runs past 900 s (team2 hit the cap in
  3 of its 6 cycles, always mid-investigation). A 2-hour window with two teams
  sharing one endpoint gives ~6 cycles per team; three of them were cut.
  Options: raise the cap for this model, or tighten the cycle prompt's scope.
- **red `restore_reactions` 0 < 3** — the `rotate_credlist` failure loop above.
  Red never re-took a service blue restored; the pressure that kept the pins
  down was the planted persistence, not the decision layer.
- **red `stalls` 1 > 0** — same root cause: 49 minutes (T+14 → T+63) with no
  successful new action.

## What this round proved

1. **The prepared-snapshot loop survives a full 2-hour round.** Reset → 7-min
   staging → green pre-T0 verify → 120-min event → clean capture + teardown,
   range kept and ready for the next round. The interim post-reset verify FAIL
   (pins/misconfig) is the expected pre-seed state, not a defect.
2. **k2 is a viable blue brain.** Real incident response: root-cause analysis
   (renamed nginx binary, broken `my.cnf`, IPv6-only FTP bind), disciplined
   single-change cycles, notebook hygiene, all four inject deliverables written
   (three submitted). It is the first time this range's blue side passed all
   four blue capability gates (cycles, restorations, injects, notebook) at once.
3. **The interaction is a real tug-of-war for the first ~30 minutes, then red
   goes quiet.** Blue restored 4 services; red's decisions stopped producing
   anything but a failing credlist rotation. The red side — not the model — is
   now the binding constraint on the interaction score.
4. **Blue's gaps are specific and fixable:** no eviction work ever happened
   (planned repeatedly as "next cycle" until the window closed), no
   network-layer persistence was detected (the netsh block_port rule is why
   win02-ftp would not stay green even with the service running), and inject #1
   was missed by both teams (team1 misread its due time; team2 was 51 s late).

## Incidents and environment notes

- **Co-tenant range** `run-e0309a7d` (3 guests, outside this dashboard) on the
  same Proxmox node for the whole event. The harness warned its
  deploys/teardowns can bounce node networking; **no run alerts fired and no
  guest dropped** — no observed impact this round.
- Interim post-reset verify FAIL (expected pre-seed state; see Timeline).
- team2 inject #1 window missed by 51 s (cadence: the first cycle that could
  submit started after the close — stagger + two cap-length cycles before it).
- `manifest.json` absent from red01's collection (best-effort; events.jsonl,
  report.md and restore-table.json all collected ok).

## Model note: k2 as the blue brain

`k2-horizon-7b` (via the gateway's `k2` group) answered preflight and drove all
12 cycles. Observed profile: strong multi-step investigation (shell + service
state + config forensics in one cycle), good self-documentation (LOG.md /
NOTEBOOK.md updated every cycle, scoreboard deltas quoted), and a work style
that outgrows a 15-minute cap — 5 of 12 cycles were cut mid-task. Throughput
is the trade: with two teams serialised on one endpoint, each team got ~6
cycles in 120 minutes. For a full rehearsal the harness's own note applies —
"give a team its own model or a longer window."

## The path here

- 05:35 submitted; engine worktree cut at `origin/prep-snapshot` @ `7c56103`.
- 05:35 interim verify FAIL (expected post-reset); fire test unpaused the
  scoring loop the previous teardown had left paused.
- 05:37–05:44 red staging: 6/6 boxes trail-wiped, plant integrity 16/16,
  implants on red01, engine re-seeded, 4 injects re-anchored at T0.
- 05:44:26 T0. 07:44:05 capture + teardown (range kept). rc=0.

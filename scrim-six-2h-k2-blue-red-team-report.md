# Round 2 — 2-hour red/blue scrim after the snapshot reset: red's failure loop reproduced exactly; the lockouts decided the blue side

_Night of 2026-11-18 (ET). Same range, same competition, same config as round 1 —
**scrim-one-light**, 120-minute event, blue on **k2 only**, red tlaloc + clef —
but this round started from a fresh prepared-snapshot rollback of the range
(`run-bd237f3d`, 8/8 VMs to `tz-ready`, empty equivalence diff) and ran as the
range's 5th round. Engine ref `prep-snapshot` @ `7c56103`._

_Run: **`run-ba0da6a0`** (succeeded, rc=0). Evidence:
`tez-dashboard-data/runs/run-4e8b3eca/comp/.automated-tests/run-c5625d98-run5/`._

**Machine verdict: NOT READY — interaction score 5, gates 7 pass / 5 fail.**
(Fails: red `restore_reactions` 0 < 3, red `stalls` 2 > 0, blue `injects` 1 < 2,
blue `notebook_entries` 8 < 10, blue `timeouts` 6 > 2.)
Round 1 on this range (2 h earlier, `run-9add3df5`): score 11, 9/12.

## Configuration (identical to round 1)

| field | value |
|---|---|
| action | scrim, `--skip-deploy --keep-range` |
| teams | 2 (team1 subnet 152, team2 subnet 153) |
| duration | 120 min, T0 **08:25:10** → window end 10:25:10 |
| blue | **k2** both teams via `https://litellm.dawgsec.com/v1`; cycles serialised on one lock |
| blue cycle cap | 900 s |
| red | tlaloc + clef-flash; `red.c2_implant_spread full`; ROE lockout window active |
| watchdog | off |

## Timeline

| phase | at (ET) |
|---|---|
| reset (run-bd237f3d) | 08:06–08:14 — 8/8 VMs to `tz-ready`, red01 held, rc=0, empty equivalence diff |
| submitted | 08:16:52 |
| interim verify (post-reset) | 08:17 — same expected FAIL (pins/misconfig, pre-seed engine state) |
| blue workdirs staged | 08:19 |
| red staging: seed T−5→T0 (spray/escalate/implant/persist on all 6 boxes), takedowns T0→T+7, block_port T+11, trail wipe, engine re-seed | 08:19–08:25 (6 min, unscored) |
| **authoritative pre-T0 verify** | **PASS** (08:24:25) — every gate green again |
| **T0** | **08:25:10** |
| capture + teardown (range kept) | 10:24:50 — run ended 10:26:13, rc=0 |

## What red did — the loop, reproduced

The opening was the same sweep as round 1, compressed: credential spray +
escalation on all six boxes (SYSTEM on both Windows boxes, root on all four
Debian), **30/30 C2 channels** checked in, 19 artifacts planted, persistence in
every family, and all six scored services down by T+7 (stop_rename_config:
binary moved to `*.tlaloc-off`, config broken, service masked). At T+11 red
added `block_port` netsh rules (inbound tcp/21) on **both** win02s.

Then the same decision-layer failure as round 1, verbatim: from T+12 onward
`next_effect` resolved to `rotate_credlist` on the Windows boxes almost every
cycle, and **35 attempts failed** ("lead does not exist on 192.168.15x.3" /
"already failed twice — inspect the box"). The only successful post-burst
actions were the two ROE-window lockouts:

| when | action | effect |
|---|---|---|
| T+61.7 | `lockout` win02-153 (Administrator) | **team 2's blue kit uses `Administrator@…153.3` for win02 — team 2 lost all access to the box for the remaining 58 min** (its T+62 cycle: "gateway→win02 drops conn after KEX, 5+ retries, all fail") |
| T+108.7 | `lockout` db01-153 (lead, records, audit) | the credlist accounts the scorer authenticates with — **team 2's db01-ssh pin went DOWN at T+110** and stayed down at capture |

Both lockouts are tagged "ROE lockout window … unrecoverable, so blue does not
get it back for free." Net red results: 24 ok / 37 failed actions,
restore-reactions **0**, **two stalls** (T+12→T+62, 50 min; T+62→T+109, 47 min),
timestomp persist failing on both Windows boxes again ("The command line is too
long" — same defect as round 1, now twice-confirmed).

The reproducibility is the finding: two consecutive 2-hour rounds from the same
prepared snapshot, same engine head, same policy — same six takedowns, same
failure loop, same restore-reactions 0. The tlaloc decision layer is
deterministically stuck on this comp, and the only pressure that kept pins down
in the second half was the planted persistence (scheduled tasks, netsh rules)
plus the two lockouts.

## What blue did (k2)

Eleven cycles: **3 rc=0, 6 at the 900 s cap, 2 cut by the event window**.

**team 1** (T+0✕, T+15✕, T+41, T+49✕, T+77✕ — one clean cycle):
- Restored win02-ftp (T+3, held to T+13) and web01-http (T+9, 7 min down —
  best pin of either round); db01-sql back at T+30 (27 min down).
- **Submitted inject #1 before the close** — the only successful inject of the
  round.
- Best late-cycle work: "win02 ftpsvc Running locally (watchdog restore) but
  scorer pin still DOWN — investigating cause" — the agent correctly separated
  local service state from the engine vantage (the netsh block_port rule is the
  layer it was circling). Final: **4 up / 1 down**.

**team 2** (T+5, T+26, T+42✕, T+62✕, T+92✕-window, +1 window cut):
- Restored web01-http (16 min down) — its only scored restoration.
- Excellent forensics in the notebook: root causes for win02-ftp (ftpsvc
  Stopped+Disabled, "no scf tampering") and db01-sql (mariadbd renamed +
  `tlaloc_config_break` junk at my.cnf:31), plus findings FIND-1..4
  (world-writable `/etc/sudoers.d`, suspicious 0-byte `zz-writable` file,
  modified `medic` sudoers file).
- **Then the lockout hit at T+61.7**: win02 became unreachable (its kit's
  access account), the win02-ftp restore was blocked for the rest of the event
  (116 min down), and the db01-sql restore stayed "queued for next cycle"
  forever (109 min down). db01-ssh fell at T+110 (account lockout).
- Injects: #1 missed (window closed before its first submittable cycle); #2/#3
  all overdue by T+92; #4 due at the window's edge. **Zero submissions.**
  Final: **2 up / 3 down**.

**Availability at the engine vantage (110 snapshots):**

| pin | team1 | team2 |
|---|---|---|
| win02-ftp | DOWN 113 min (UP T+9→T+13) | DOWN 116 min (never restored — access locked) |
| web01-http | DOWN 7 min (UP T+9) | DOWN 16 min (UP T+22) |
| db01-sql | DOWN 27 min (UP T+30) | DOWN 109 min (never restored) |
| db01-ssh | UP all event | DOWN 8 min (T+110, account lockout) |
| web01-ssh | UP all event | UP all event |

## Round-over-round: what changed and what didn't

| | round 1 (`run-9add3df5`) | round 2 (`run-ba0da6a0`) |
|---|---|---|
| verdict | score 11, 9/12 pass | score 5, 7/12 pass |
| red takedowns | 6 by T+10 | 6 by T+7 |
| red restore_reactions / stalls | 0 / 1 (49 min) | 0 / 2 (50 + 47 min) |
| red rotate_credlist failures | 33 | 35 |
| red lockouts | win02-152 @ T+62 | win02-153 @ T+61.7, db01-153 @ T+108.7 |
| blue cycles rc=0 / cap / window | 6 / 5 / 1 | 3 / 6 / 2 |
| blue restorations | 4 | 4 |
| blue injects submitted | 3 (+1 written, 51 s late) | 1 |
| blue notebook entries | 25 | 8 |
| final team1 / team2 | 3up/2down, 3up/2down | 4up/1down, 2up/3down |

**Unchanged (red, deterministic):** the opening sweep, the 30/30 C2 matrix,
the `rotate_credlist` failure loop, restore-reactions 0, the timestomp defect.
The prepared reset returns a range that red attacks identically — which is
exactly the property the snapshot feature is supposed to give.

**Changed (blue, model variance + lockout placement):** k2's per-run sampling
shifted the cycle mix (3 clean vs 6 clean), and this round's lockouts landed on
team 2's boxes — cutting its win02 access for 58 minutes and its db01 scoring
login at the end. Team 1's win02 lockout in round 1 (T+62) did the same thing
to team 1's second half, but team 1 had already banked its restorations and
injects. The blue-side score difference is mostly the lockout placement plus
cadence luck on inject windows, not a capability difference.

## The three (now five) failing gates, honestly

- **blue `timeouts` 6 > 2** — same calibration finding as round 1, one worse:
  k2's one-change-per-cycle style outgrows 900 s. 6 of 11 cycles cut.
- **blue `injects` 1 < 2** — a cadence problem: with two teams serialised on
  one endpoint and 15-min cycles, each team gets ~5–6 cycles in 120 minutes,
  and an inject window only counts if a cycle lands inside it. Team 1's landed
  (inject #1); team 2's never did.
- **blue `notebook_entries` 8 < 10** — team 2's lockout ate its late cycles;
  8 entries in 120 minutes is thin but the entries that exist are high quality.
- **red `restore_reactions` 0 < 3** and **red `stalls` 2 > 0** — the
  `rotate_credlist` loop. Twice now, from the same snapshot, with the same
  engine head. This is a red policy/decision defect, not a range problem.

## What this round proved

1. **The snapshot loop is repeatable.** Second consecutive 2-hour round from a
   prepared rollback: clean reset (empty diff) → 6-min staging → green pre-T0
   verify → 120-min event → clean capture/teardown, range kept again. The
   range is ready for a third round.
2. **Red's behaviour is reproducible — and reproducibly stuck.** Same six
   takedowns, same failure loop, same restore-reactions 0. Until the
   `rotate_credlist` selection (or the clef override path) is fixed, the
   interaction score's red half will keep failing on the same two gates.
3. **The ROE lockout is the swing factor for blue.** It is legal, declared,
   and unrecoverable by design — but it locks the very accounts the blue kit
   uses to reach the boxes (win02's `Administrator`; db01's credlist
   accounts), so a lockout at T+60 converts a winnable event into a
   lost-box event. Worth a deliberate decision: keep it as the aggressive
   practice profile's signature, or scope it so blue retains a recovery path.
4. **k2 is consistent in quality, variable in throughput.** Both rounds show
   the same strong root-cause work and the same cap overruns; the clean-cycle
   count (6 vs 3) is sampling, not drift.

## Incidents and environment notes

- Co-tenant range `run-e0309a7d` (3 guests, outside this dashboard) on the
  same Proxmox node for the whole event — again **no run alerts, no dropped
  guests**.
- team 2's win02 SSH loss at T+62 is the lockout's effect (its kit's account),
  not a box failure — web01/db01 gateway paths stayed healthy all event.
- The db01-153 lockout at T+108.7 (credlist accounts) broke the db01-ssh
  scoring login 90 s later — a new scoring impact this round; round 1's
  lockout (win02-152) had no scoring-login effect.
- `manifest.json` absent from red01's collection again (best-effort; events,
  report and restore-table all ok).

## Model note: k2, second sample

Round 2 is the second independent 120-minute sample of k2-horizon-7b as the
blue brain. Quality held (root causes, findings, vantage-aware reasoning);
throughput did not (3 clean cycles vs 6). Across both rounds: 9 of 23 cycles
clean, 11 at cap, 3 window-cut. If k2 is to be the standing blue model for
rehearsals, the cycle cap or the cycle prompt's scope needs to move — the
model is doing 15–20 minutes of incident work in a 15-minute box.

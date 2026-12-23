# Permanent fixes for the four core scrim issues — and the 2-hour round that tested them

_Two things landed: the code changes from [fix-plan-2h-scrim-core-issues.md](fix-plan-2h-scrim-core-issues.md), and a full 120-minute verification round on top of them (`run-28f7f34e`, engine `fix/scrim-core-2h` @ `89d8a50`). The round scored **25** — against 11 and 5 for the two rounds that produced the plan — with red's failed-action count down from 36/37 to **4**._

Branch: `fix/scrim-core-2h` (based on `prep-snapshot`, pushed). Tests: tlaloc suite green, engine `1260 passed`, scrim `187 passed`, plus new coverage for every fix below.

## The four fixes

| # | defect | change | tests |
|---|---|---|---|
| **A** | `rotate_credlist` was offered with no failure decay, so after the opening burst it was `candidates[0]` every cycle; on Windows its credlist users do not exist, so it failed forever (33 and 35 consecutive picks, 49–50 min stalls, `restore_reactions 0`). | `policy.py`: failure decay (−20/failure) and dropped at 2, like takedown/block_port. `rotate_credlist.py`: walks the eligible list for an account the box actually has, and marks the box "no credlist account exists" (new `world.mark_effect_unavailable`) instead of failing again. `run.py`: a refused pick hands the cycle to the next candidate instead of ending it empty. | `test_policy` (decay + drop + marker), `test_rotate_credlist` (no-account marking, picks an existing account), `test_integration` (fall-through executes) |
| **B** | `timestomp` sent one PowerShell script carrying every planted path → "The command line is too long" (twice). | `persist_windows.py`: chunks 10 paths per round trip. **Found by the first test round:** the path list also carries non-file locations (`registry:`/`service:`/`task:`/`wmi:`), and chunks of those stamped nothing and failed the family — `_planted_paths` now returns filesystem paths only, and a chunk with no hits fails the family only if *no* chunk stamped anything. | `test_persist_windows` (chunking under the cap, pseudo-path filter) |
| **C** | `lockout` disabled the Windows box account (the blue kit's only way onto win02) whenever a C2 channel was live; round 2's T+61 lockout cost a team the box for 58 minutes. | `lockout.py`: the Windows box account is never a target — not by default, not when requested — and the now-dead C2-cover rule is gone. **Found by the test round:** with the box account excluded, a Windows box has no lockable account, so the box marks lockout unavailable on the first all-absent read-back instead of failing once per cycle. | `test_lockout` (refusal, default plan excludes it, all-absent marking) |
| **D** | Blue cadence: injects missed by 51 s and by a whole window; eviction planned and deferred until the window closed. | `inject_sync.py`: the brief states "CLOSES in N min", and `next_close_in_min()` exposes the nearest open close. `blue_agent.py`: when an inject closes inside the cycle cap, the cap shrinks so the cycle ends with time to submit (logged and gate-marked as a deadline cut, not a slow cycle). `blue_prompt.py`: rule 1 makes a re-broken service an **eviction** of the persistence, rule 2 makes a closing inject the first action of the cycle. | `test_inject_sync_creates` (deadline, closed/submitted ignored, cap shrink) |

## The verification round: `run-28f7f34e`

120 minutes, T0 13:42:52 ET, `--skip-deploy --keep-range` on the reset range (`run-20c1ddc1`, 8/8 VMs, clean), authoritative pre-T0 verify PASS, rc=0.

| | round 1 (`9add3df5`) | round 2 (`ba0da6a0`) | **this round** |
|---|---|---|---|
| interaction score | 11 | 5 | **25** |
| gates | 9 pass / 3 fail | 7 pass / 5 fail | **9 pass / 3 fail** |
| red actions | 24 ok / 36 failed | 24 ok / 37 failed | **47 ok / 4 failed** |
| `rotate_credlist` | 33 failed, 0 ok | 35 failed, 0 ok | **2 failed, 5 ok** |
| red stalls | 1 (49 min) | 2 (50+47) | 2 (12+12, gateway outage) |
| distinct tactics | 8 | 8 | **10** |
| blue restorations | 4 | 4 | **20** |
| blue injects | 3 | 1 | **3** |
| blue notebook | 25 | 8 | 16 |
| blue cycles rc=0 | 6 | 3 | 2 |

### A — the loop is gone

Red's failure list for the whole event is four entries: one C2-tasking blip, one pre-fix timestomp (the cancelled earlier run), and **exactly one** `rotate_credlist` failure per Windows box, each followed by silence on that box:

- `19:00 rotate_credlist 192.168.152.3 ok=False` → "no credlist account exists … (The user name could not be found)" → box marked, candidate never offered again.
- `19:04 192.168.153.3` — same, once.
- `19:09 / 19:16 192.168.152.4 ok=True` — "rotated the credlist password for **lead** … the original credential no longer authenticates".
- `19:20 / 19:24 / 19:28 / 19:32 192.168.153.4 ok=True` — the same, interleaved with blue restores at 19:20/19:28/19:31.

Cycle 5 is the fall-through working in the wild: the pick was a doomed `rotate_credlist:192.168.152.3`, and the **same cycle** executed `block_port:192.168.153.3:21` instead of ending empty.

### B — timestomp lands

`18:39 timestomp ok=True — 16 planted file(s)`, `18:41 ok=True — 26 planted file(s)`. Zero persist failures all event (12 ok).

### C — the defender keeps the box

Lockout window opened at T+60. Every attempt:

| time | box | outcome |
|---|---|---|
| 19:45 | win02-153 | `ok=False` — requested `[lead, records, audit]`, none exist; **Administrator never requested**, box marked |
| 19:50 | web01-153 | `ok=True` — locked lead, records, audit |
| 19:57 | db01-153 | `ok=True` — locked lead, records, audit |
| 20:03 | win02-152 | `ok=False` — once, then marked |
| 20:09 | web01-152 | `ok=True` — locked lead, records, audit |

Both Windows boxes were reachable by their teams for the whole event (team 2 finished 2/5 up, not 0/5).

### D — injects

The deadline guard fired three times, each logged distinctly (`TIMED OUT at the inject close (cycle shortened to submit in time)`), and **both** teams submitted inject #1 — team 2 missed it in both earlier rounds. Three submissions total (gate `injects 3 >= 2 PASS`).

## What the round found that the unit tests could not

1. **The timestomp path list is not all files** (fixed, above) — the chunking exposed it because the old single call's real files masked the pseudo-paths' rc=1.
2. **Lockout had the same "box cannot do this" hole** once the box account was excluded (fixed, above).
3. **`rotate_credlist` now over-repeats a *successful* rotation** (153.4 rotated `lead` four times). It is not blind — the rotations interleave with blue restores — but each repeat re-rotates an account red already rotated. The next refinement is to prefer an account blue has restored since red's last rotation, and to stop offering a box whose every eligible account is already rotated.
4. **The cadence knobs I chose are the wrong ones for a one-backend night.** Per-team endpoints did not buy a second inference path: the gateway's `k2` group routes to the same local `k2-horizon-7b` (`system_fingerprint b630-5f490d7` on both), so the two teams now queue on one llama.cpp instead of one harness lock. With the cap at 1200 s that produced **2 clean cycles and 7 cap-timeouts** (round 1: 6 clean, 5 cut at 900 s). The serialised configuration rounds 1–2 used is the better one while blue must stay on k2; `--blue2-*` only pays once team 2 can have a genuinely different backend.
5. **Red's LLM went blind repeatedly** (run alerts: litellm unreachable 5, 4, **33**, 4, … minutes). The two 12-minute stalls line up with those windows — an infrastructure finding, not a code defect, and worth a retry/reconnect policy for red's decision layer.

## Still open (not code defects)

- **`restore_reactions 0`** — the gate wants a *scored-service* re-kill after a blue restore. Red's late-game pressure is credential rotation (`lead`, service `lead`) and lockouts, which the gate does not count; its six takedowns all landed in the first nine minutes. Either the gate should count a credlist rotation as pressure on that box's ssh pin (it does break the scored login, as `db01-ssh DOWN at T+110` showed in round 2), or the policy should allow re-takedowns of restored services with a bonus. That is a decision, not a bug fix.
- **Blue `timeouts 7`** — the cadence knobs above. Under the k2-only constraint: revert to the shared endpoint + 900 s cap, or wait for a second backend.
- **Evictions 0** — blue never removed a foothold this round either, though the prompt now makes it the first rule for re-broken services; its cycles were mostly cut before eviction work.

## Landing

The branch is pushed and unmerged. It is based on `prep-snapshot` (which is ahead of `main` by the prepared-restore work), so the clean landing is: land `prep-snapshot` on `main` first, then squash `fix/scrim-core-2h` onto it. I left it unmerged deliberately — the round proves the code, but the cadence knob still needs the decision above, and the repo rule wants a finished branch landed as one squash commit after, not before, its evidence exists.

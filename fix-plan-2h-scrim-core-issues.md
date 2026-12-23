# Permanent fix plan — the four core issues from the two 2-hour k2 scrims

> **Status (2026-11-19): implemented and live-tested.** A, B and C are fixed on
> `fix/scrim-core-2h`; a full 120-minute round on that branch scored **25** (rounds that
> produced this plan: 11 and 5) with red's failed actions down from 36/37 to 4. The round
> also found and fixed two follow-on defects (the timestomp pseudo-path list, the lockout
> box marking) and showed that the per-team-endpoint cadence knob is wrong while blue must
> stay on one k2 backend. See
> [fix-report-scrim-code-fixes-and-test-round.md](fix-report-scrim-code-fixes-and-test-round.md).


Source: [scrim-five-2h-k2-blue-red-team-report.md](scrim-five-2h-k2-blue-red-team-report.md) (round 1, `run-9add3df5`, score 11, 9/12) and [scrim-six-2h-k2-blue-red-team-report.md](scrim-six-2h-k2-blue-red-team-report.md) (round 2, `run-ba0da6a0`, score 5, 7/12), both on range `range-4a0a3d1f`, engine `prep-snapshot` @ `7c56103`. Engine tree inspected at `tezcatlipoca-engine/` (local `main` @ `337e699`; the runs executed `prep-snapshot` @ `7c56103` — fixes land on `main`, merge `prep-snapshot` forward or land there and re-merge, per the branch's own rule that a prepared range runs the code its snapshot carries).

## What is NOT broken (do not spend effort here)

- **The prepared-snapshot loop.** Two consecutive 2-hour rounds from clean resets (empty equivalence diffs, `run-3cd6a4f4`, `run-bd237f3d`), 6–7 min staging, green authoritative pre-T0 verify both times, clean capture/teardown, range kept. Proven twice; leave it alone.
- **The opening red sweep.** Same six takedowns by T+7–T+10 both rounds, 30/30 C2 channels (6 boxes × 5 transports, db01's mtls/wg included), 19 planted artifacts, persistence in every family. The seed and plant paths are sound.
- **The interim post-reset verify FAIL** (pins/misconfig) — expected pre-seed state, not a defect.
- **k2 as blue brain** — quality held across both rounds (root causes, findings, vantage-aware reasoning). The problems are cadence/scheduling, not the model.

## Issue A — red's decision loop wedges on `rotate_credlist` (twice-confirmed; causes `restore_reactions 0` and the stalls)

**Mechanism (verified in code + logs):**
1. `policy.candidates()` (`tlaloc/tlaloc/policy.py:557-561`) offers `rotate_credlist` at `BASE_SCORE 30` + focus bonus 5 with **no failure decay** — unlike takedown (`:509-511`, `-20*fails`, dropped at ≥2), block_port (`:535-547`, `-10*fails`, dropped at ≥2), implant_channel (`:446-452`, `-10*fails`).
2. After the opening burst every takedown candidate is skipped (service already down, `:490`), so `rotate_credlist` is `candidates[0]`; the deterministic pick is literally `candidates[0]` (`decide.py:361/423/465`).
3. On Windows boxes the credlist users (`lead`/`records`/`audit` from `users.json`) **do not exist as local accounts**, so `rotate_credlist.run()` fails at `_exists` (`effects/rotate_credlist.py:137-139`) with "lead does not exist" — a real failure (`refused=False` in `effects/__init__.py:78`), counted toward the per-box retry budget.
4. After 2 failures `check()` (`:116-118`) raises PolicyError → `execute()` converts it to a refused `Result(False, "precondition: …")` — which does **not** increment the budget and is still recorded as a failed action. The candidate is still offered at full score, so next cycle the picker chooses it again. Net: 33–35 consecutive doomed picks, 49–50 min stalls, zero restore-reactions — exactly what both RED-TEAM.md decision logs show (cycles 4–38 all `next_effect → rotate_credlist:192.168.15x.3`).

**Fixes (root, in order):**
1. `policy.py` candidates: make `rotate_credlist` failure-aware exactly like takedown — `fails = self.world.failure_count("rotate_credlist", ip)`; skip the candidate at `fails >= 2`, score `- 20 * fails`. One anchored edit at `:557-561`.
2. `effects/rotate_credlist.py` `check()`: OS-aware eligibility — when no explicit `user`, walk `eligible_users()` and probe each with the existing `_exists()`; if none exist on the box, raise `PolicyError("no credlist account exists on {ip} to rotate")` — a **refusal** (not counted, not recorded as a failed action), so the first doomed attempt never happens and the picker moves on. (This is the true root fix: the effect was picking an account that cannot exist on a Windows box.)
3. `run.py` `_run_candidate` (`:265-274`): on a PolicyError refusal of the chosen candidate, fall through to the next candidate in `candidates` (same pattern `_extra_pressure` already uses) instead of ending the cycle with zero executed actions. This kills the stall symptom for *any* doomed candidate, not just this one.

**Tests:** `tlaloc/tests/test_policy.py` — candidate list for a Windows box with 2 prior rotate_credlist failures must not contain it; score decays after 1 failure. `test_rotate_credlist.py` — `check()` raises PolicyError (not a run failure) when the only eligible users don't exist on the box (FakeSSH scripted `net user` → rc=1). `test_decide.py` replay fixtures must still pass (they assert recorded behaviour; a change that alters the chain fails there offline). Plus a `run.py` test: chosen candidate refused → next candidate executes.

## Issue B — `timestomp` persist fails on Windows: "The command line is too long" (twice-confirmed)

`effects/persist_windows.py:326-339` builds one PowerShell script embedding **every** planted path in a `foreach` array; win02 carries ~20 planted paths after a full plant, the string crosses the Windows 8191-char command line over SSH, and `_send` fails. (The artifact *check* was already fixed to one anchor at `:357-361`; the body was not.)

**Fix:** chunk `paths` into batches (≤ 24 per `_send`), accumulate the `TS|` lines and restore recipe across calls; fail only if a chunk errors and no paths stamped at all. **Test:** `tests/test_persist_windows.py` with a large `_planted_paths` list asserting every generated script stays under the limit and the recipe covers all paths.

## Issue C — ROE lockout bricks the scrim's blue access path (round 2: team 2 lost win02 for 58 min, db01-ssh pin down at T+110)

**Mechanism:** `effects/lockout.py` `_targets` (`:110-118`) locks the credlist **plus the box account** — on Windows that is `Administrator`, and `off_limits` (`:22-34`) deliberately does not protect it on Windows; `_plan` (`:128-133`) drops it only when there is *no* live C2 channel. With 30/30 channels live, Administrator was locked. But in the scrim, `Administrator` + issued box password is **the blue kit's only path to win02** (`mybox`: `sshpass … Administrator@192.168.<tid>.3` via the engine gateway) — locking it removes the defender entirely, not just scores pressure (a human team has console access; the agent does not). Locking the credlist on db01 additionally flipped the scorer's own authenticated pin (db01-ssh DOWN at T+110) — measurement corruption on top.

**Fix (recommendation — this one is a design call, flagging it per the repo rule):** make the issued box account untouchable on **every** OS: in `off_limits`, protect `box_username()` ("Administrator" on Windows) unconditionally, not just via the C2-channel rule. On this comp that leaves win02 with no lockable accounts (credlist users don't exist there) → lockout refuses on win02, still works on the Debian boxes where it breaks credlist logins (the same scored impact `rotate_credlist` is designed to produce). The C2-cover rule for red's own SSH path stays. **Config-only alternative** if the club wants lockout gone from rehearsals entirely: `red-aggressive.yaml` `windows: {lockout: 0}` — no code change. **Tests:** `tests/test_lockout.py` — Administrator is never in the lock plan on Windows even with a live channel; refusal when it is the only account.

## Issue D — blue cadence: shared endpoint lock, 900 s cap vs k2's work style, inject windows missed

Observed across both rounds: 23 cycles total, 9 clean / 11 cap-cut / 3 window-cut; injects 3 then 1; both teams serialised on one k2 lock → ~5–6 cycles per team per 120 min; team 1 misread an inject due time (thought T+80, closed T+35), team 2's first submittable cycle landed after the #1 close; eviction was deferred "next cycle" until the window closed.

**Fixes (scrim side; mostly config, one code change):**
1. **Per-team endpoints (config, no code):** submit with `blue_model=k2` + `llm_base_url=https://litellm.dawgsec.com/v1` for team 1 and `blue2_base_url=http://10.0.0.143:8082/v1` + `blue2_model=k2-horizon-7b` for team 2 — the local llama.cpp backend that served the earlier 10-min rounds (`run-0c785371`) and answers in ~0.5 s. The dashboard already passes `blue2_*` through (`dashboard/runner.py:192`). This removes the serialisation: the two locks are per (url, model), so both teams cycle concurrently.
2. **Cycle cap for k2 (config):** `--cycle-timeout 1200` for k2 rehearsals (the harness's own warning prints 1500 s; 900 s cut 11 of 23 cycles mid-task). With per-team endpoints, 1200 s gives ~4–5 full cycles per team per hour instead of 5–6 half-cut ones.
3. **Inject-window guarantee (code, small):** `scrim/blue_agent.py` `blue_feed_loop` — before starting a cycle, read the open injects' close times (already fetched by `inject_sync.inject_brief`); if an unsubmitted inject closes within `cap + margin`, shrink this cycle's effective cap to `close - now - 120 s` so the cycle ends in time to write and `./submit-inject`. Prevents the "cycle starts 5 min before close" miss class permanently. Also render "closes in N min" in `blue_prompt.py`'s inject brief (it prints due times; make the countdown explicit — team 1's misread).
4. **Eviction rule (prompt, one line):** in `blue_prompt.blue_cycle_prompt`'s one-change rules, add: "if a service you restored last cycle is DOWN again, your one change this cycle is evicting the persistence mechanism on that box (schtasks / HKLM Run / new services / cron / systemd units), not re-restoring." Both teams wrote exactly this intention and then deferred it; making it the rule closes the `evictions 0` gap.

## Rollout and verification

1. Branch off `main` in `tezcatlipoca-engine`; one branch per issue or one branch with four commits — land as a **single squash commit** on `main` per the repo rule (fetch/rebase first; push after changes; never push secrets).
2. `python3 -m pytest tlaloc/tests/ -q` plus the engine suite; the replay fixtures (`tests/fixtures/decisions-recorded.jsonl`) must pass unchanged in behaviour for legal candidates and show the new refusals only where the fixtures encode the bug.
3. Merge `prep-snapshot` into `main` (or land on `prep-snapshot` and re-merge) so the next prepared range carries the fix — **a prepared range runs the code its snapshot carries, so the current range must be re-prepared with a deploy before the fix is live on it**.
4. Verify on the kept range via the dashboard: `redeploy --mode prepared` (or a fresh `--hold-start` deploy to re-snapshot), then a **60-min scrim** (`--skip-deploy --keep-range`, duration 60, per-team endpoints, cap 1200, k2) checking: decision log shows no repeated doomed pick (no `rotate_credlist` after its 2nd failure; refusals don't recur as picks); `timestomp` ok on win02; lockout (window = last 60 min — use a 90-min run so the window actually opens, or set `windows.lockout` explicitly for the test) never lists Administrator; blue `restore_reactions` ≥ 3, `timeouts` ≤ 2, injects submitted inside windows, ≥1 eviction.
5. Then the full **2-hour round** to confirm the interaction score moves off the red-side failures (restore_reactions, stalls) and blue gates (timeouts, injects, notebook) all pass; write the report next to scrim-five/six.

## Open decisions for you

- **Lockout scope** (Issue C): code rule "never lock the issued box account" (recommended) vs `windows.lockout: 0` for rehearsals (config-only). The round-2 evidence says locking Administrator converts a winnable event into a lost-box event for the agent.
- **Cycle cap vs prompt scope** (Issue D2): 1200 s cap with per-team endpoints (recommended, fewer/better cycles) vs keeping 900 s and tightening the prompt to one action — the latter keeps the `timeouts` gate honest at the cost of more, thinner cycles.
- **Co-tenant range** `run-e0309a7d` on the same Proxmox node: no observed impact in either round, but it should be moved off the node before a real competition — outside this plan's code scope.

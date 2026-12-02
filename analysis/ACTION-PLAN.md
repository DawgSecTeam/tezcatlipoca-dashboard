# What 247 runs say to fix — tezcatlipoca / tlaloc / dashboard

Synthesis of the 247 per-run summaries in `analysis/summaries/` (one per run dir in
`~/tez-dashboard-data/runs/`), the 87 scrim evidence sets behind them
(`analysis/scrim-metrics.json`), and the earlier cross-run ledgers
(`FINDINGS-LEDGER.md`, `failure-signatures.json`, `scrim-metrics.csv`).

**1 064 tagged findings** were recorded across the 247 summaries: 524 `[engine]`, 288
`[dashboard]`, 92 `[harness]`, 84 `[tlaloc]`, 62 across the competitions. Every run
yielded at least one finding, including the eleven that succeeded cleanly.

---

## 1. The headline: no rehearsal has "passed" since 17 November, and the gate table is why

| window | scored scrims | verdicts | blue `cycles_rc0` | `restore_reactions` | blue restorations |
|---|---|---|---|---|---|
| Nov 12–13 (90–190 min) | 5 | 2 GREEN, 2 NOT READY, 1 NO INTERACTION | 0–18 | 0, 0, 0, 64, 73 | 0–46 |
| Nov 16–19 (5–130 min) | 12 | 1 GREEN, 9 NOT READY, 1 FAILED, 1 NO INTERACTION | 0–7 | 0–34 | 0–24 |
| Nov 23–25 (8–40 min) | 14 | 4 NOT READY, 5 NO INTERACTION, 5 FAILED | 0–4 | 0–4 | 0–8 |

Across all 31 scored sets: 3 GREEN, 15 NOT READY, 7 NO INTERACTION, 6 FAILED RUN. The three
GREENs are the three longest 2-team runs (155, 94 and 94 min). Every run after 23 November
used a window of 8–40 minutes and failed. The interaction gates are not window-aware:
`cycles_rc0 ≥ 2` against a 900–1500 s per-cycle budget in an 8-minute window is
unreachable by construction, and the pacing table pins an 8-minute event in
`phase: endgame` at minute 0. **The competition cannot be "ready" under the shape it is
now being run in.** This is the single most consequential finding of the review, because
it means the last six weeks of rehearsal data measure gate arithmetic, not the competition.

**Action:** make the gate table window- and field-aware before the next rehearsal —
either derive thresholds from `duration_min × teams` (as `min_team_takedowns` already does)
or refuse to score a run whose window cannot afford the gates, printing the arithmetic.

Two further gate-accounting defects make even a *scoring* run untrustworthy:

- **`restore_reactions` can only fire on a re-kill, and red has no re-kill policy.** In
  run-d9fcfb56 clef answered 25/25 decisions, red polled a blue restore at 03:11:27, and its
  next action 6 s later was `rotate_credlist` — not a re-kill. The gate therefore fails
  whenever red is working as designed, and it has never passed on scrim-one-light (0, 0, 0
  across three runs) even where red's sensor logged 4, 1 and 8 `blue_restores`.
- **`restorations` counts only scoreboard down→up transitions** (`scrim_report/blue_side.py`
  → `render.py`), so a snapshot series that starts late hides the interaction entirely:
  run-14f621e3's series begins at T+139, losing a T+0 kill and a T+113 restore, and the run
  is scored `FAILED RUN — parallel monologues` with interaction 0 while its own red line
  records `explicit blue_restore events: 1`.
- **`distinct_tactics` credits effects that never landed**: `rotate_credlist` is counted
  while the same run's RED-TEAM.md reports "Credential rotations: 0", and `escalate`
  self-documents as "changes no file".

---

## 2. tlaloc — the red agent is sound at killing things and broken at deciding and reporting

Ranked by how much they distort a rehearsal:

1. **clef answered 0 decisions in most runs.** Measured per run: 0/33 (run-0c785371),
   0/25 (run-14f621e3), 65/110 (run-28f7f34e), and 124/124 only in the GREEN run-3abc35ab.
   The causes are in the decision notes: `clef HTTP 401: LiteLLM Virtual Key expected,
   Received=****, expected to start with 'sk-'`, `disabled, unconfigured, or cooling down
   until <future epoch>`, and `litellm.dawgsec.com … Read timed out (read timeout=15.0)`.
   The key is pushed from `tezcatlipoca-engine/red/tlaloc_ops.py:770-773`
   (`TEZ_LITELLM_API_KEY`) — one mis-set value silently turns the red agent deterministic.
   Evidence: run-0c785371, run-14f621e3, run-28f7f34e, run-3f98122a, run-77f4d045,
   run-fa766346, run-be6e9f6f.
2. **θ = 0.60 gates near-threshold answers into silent defaults.** `pressure_count
   top_prob 0.559` and `max action p_yes 0.07` both become "deterministic pick"; all 31
   `low_confidence` events in one run are the same question, and `escalate_now` answers
   "no" at p ≈ 0.85 — structurally unreachable. Evidence: run-5662fa6d, run-4158775c,
   run-be6e9f6f.
3. **The deterministic picker dead-loops on refused actions.** The same
   `rotate_credlist` target/user re-executed for cycles 4–10 *after* the "already failed
   twice — inspect the box instead" precondition fired; the mirror defect also exists
   (same action succeeded 5× with no cooldown). The `stalls` gate then reports 0 because
   failed re-picks are not stalls. Evidence: run-9add3df5, run-ba0da6a0, run-75f845e6,
   run-deddca27.
4. **`lockout` and `rotate_credlist` take SSH down through credentials** — off the takedown
   counter, and in run-f6176a71 the result was **both teams 0 up / 5 down including the
   SSH pins**, which the gate doc says is never a target. Evidence: `INTERACTION.md
   §Final scores`, run-d9fcfb56, run-a3bb47bc.
5. **The blue_restore detector invents restores** that the scoreboard contradicts (and
   misses ones red saw). It mis-steers `priority_team`, and — because watchdog restores
   are booked as blue's — the interaction score is partly red-vs-harness rather than
   red-vs-blue. Evidence: run-3f98122a, run-ba0da6a0, run-be6e9f6f `watchdog.log`.
6. **State survives across attempts**: report cycles timestamped 3.5 h before the run's
   own T0, `footholds 8 / seed_boxes 8` against a manifest proving 1, and T0 actions
   failing on a "no live callback" left by the previous attempt. `/var/lib/tlaloc` is
   never reset between attempts on a `--keep-range` range. Evidence: run-fa766346,
   run-be6e9f6f, run-82d23a2d.
7. **Report delivery fails on success**: `nothing staged under /tmp/ba`, `RED-TEAM.md
   ABSENT` on a 30-minute event that worked (manual-flash), and a `tar: .: file changed as
   we read it` race because capture runs before `tlaloc.service` is stopped (run-3abc35ab,
   run-f44496fd — one was GREEN). Two of the estate's best runs have no red narrative.
8. **The report aggregator mis-reports**: "Impacts recorded: 0 / Blue restores seen: 0 /
   event clock 759.0 min" on a 120-minute run with 69 takedowns (run-c1cabbd9).
9. **Command-length ceiling**: `persist timestomp` → `The command line is too long`;
   the win02 implant restore is a single ~30-clause one-liner. One length failure away
   from leaving implants in a kept range (run-9add3df5, run-ba0da6a0).
10. **`stop_rename_config` disables Windows services at start-type 4**, so even blue's
    auto-restore watchdog cannot heal them (run-a745a946 `BLUE-TEAM.md`).

**Actions, in order:** give clef a valid key (and log the 401 as a *degradation* on the
report, not a note); recalibrate or remove the θ gate for action questions; make the
deterministic picker honour its own "already failed" precondition and add a per-target
cooldown; remove `lockout`/`rotate_credlist` from the scored-pin surface or count them as
takedowns; rebase the restore detector on the scoreboard (not on its own probe); wipe
`/var/lib/tlaloc` per attempt; stop the unit **before** capture; split long command chains.

---

## 3. Engine / scrim harness — one component accounts for most unbuildable ranges

**c3rberus staging failed in eight distinct ways** and is the dominant cause of the 47
`resume_deploy` failures: backend timeout 1500 s (run-c7f1dde4), `certipy-ad` unavailable
(run-40433265), `rust-openssl` not a package (run-57d8ae2d), login 401 (run-327c994e),
scoreboard inventory mismatch (run-3a343726), `build-all-iocs failed` ×8, `deploy-all-iocs
failed/timeout` ×9 (only one of which prints a count: `5/8`), and
`fetch-source probe saw nothing from 192.168.127.4 ('')` ×6 on one box.

Worse, **resume was not looping — it was walking the failure chain one fix at a time.**
Six resumes of `run-4f8dce5f/comp` across six engine commits each advanced exactly one
c3rberus sub-step and died at the next: unsigned `systemctl stop c3rberus-backend`
("Interactive authentication required", run-213a300e) → the same call with `sudo -n`
("red_scoring auth FAILED, 4 ok / 4 failed", run-1b76723f) → byte-identical auth failure
50 min later (run-21514aa0, deterministic) → `build-all-iocs failed` followed by
`deploy-all-iocs failed; 0 deployed rows` after 35 minutes spent deploying a catalog the
build had already failed to produce (run-24737a0d) → `--force-from-phase` bypassing the
phase guard (run-1f59bd06) → probe silence `10/10`. **That 35-minute deploy-after-failed-build
is a straight error-handling bug**, and the phase-guard bypass is the workaround culture
`AGENTS.md` forbids — it started immediately after run-5069a3bd was correctly refused.

Other engine-level defects, with evidence:

- **`--cycle-timeout` on the CLI is ignored** — every log prints `TEZ_CYCLE_TIMEOUT=1500s`
  while launched with 900/1200 (run-deddca27, run-f6176a71, run-c1cabbd9).
- **The fingerprint gate compares volatile fields**: `vmgenid` changes on any restore
  (run-4603207b) and iptables rules come back reordered (run-57fd7ebe) — both refuse
  good redeploys as "not a clean start".
- **Red01 disk growth is a boot race, not a capacity problem**: `red/tlaloc_ops.py
  resize_red_disk` does the PVE resize and then **one** `ssh -o ConnectTimeout=10` with no
  readiness wait on the proxmox branch, while the gcp branch polls up to 300 s — so
  `red01's disk could not grow to 60G … Connection refused` aborts a deploy after 1h31m of
  successful build (run-2cd2e47c), where the same line passed 16 h earlier
  (run-425e6b8d). The same function accepts 58G against a 60G target via a 0.9× tolerance.
- **qga `guest-exec-status` timeouts and cloud-init's stopped `ssh.socket`** kill deploys at
  phase 7 too (run-e60de9ce, run-c62529ee).
- **Preflight IP checks are fail-open wherever guests lack qemu-guest-agent**:
  `engine mgmt IP … UNVERIFIED` and `red01 IP … UNVERIFIED (137, 148, 165, 223, 262)` are
  printed and accepted, so a collision on those addresses is undiscoverable by design
  (run-425e6b8d, run-2cd2e47c, run-40ff4644 — which even lists vmid `99999999 testimage`).
- **The worktree's nakon submodule failure is swallowed**: `dashboard/runner.py:1050-1060`
  runs `git submodule update --init vendor/nakon` with `capture_output=True` and discards
  the return code, so `FileNotFoundError: 'vendor/nakon'` surfaces later from
  `infra/gates.py:286` as a cwd error (run-40ff4644).
- **A collision refusal does not always name the owner**: the CDE refusal names the other
  worktree; the derived-slot refusal names vmid and box only ("team vmid 1210 (team1/win02),
  1212 (team1/db01)", run-326dee9b) — short of `AGENTS.md`'s "refusal naming the owner".
- **`known-issues` is stale on templates**: the reclaim now submits `destroy` with
  `teams_only=True` (`runner.py:973-976`) and preflight re-adopts goldens 1140/1150-1152 and
  1418/1428-1431 "kept for reuse (rebuilt only on hash drift)" (run-326dee9b,
  run-2cd2e47c) — while FULL destroys still delete them (§3, run-1c12fe61).
- **A "tolerated failure" that is not tolerated**: the degraded golden is re-selected by
  the next mandatory step and hard-fails the phase (run-4f8dce5f).
- **`start` has no reachability preflight and no idempotency**: four successful starts on
  one range in 54 minutes (run-982cbf1a, run-e531eb45, run-8d4f0dfc, run-399305a8), plus a
  failure `ssh: connect … No route to host` between two successes (run-a3fd8cc8).
- **vmid blocks collide by construction.** `engine template 1140` + goldens 1150-1152
  (the generation scrim-one-light keeps after every destroy) blocked cde-2026 deploys
  (run-885700eb, run-ffc3e740), and the orphan `quotient-engine` vmid 1420 on 10.0.0.252
  blocked scrim-one-light for **eleven days** (run-2f49d413 → run-e6ac9353 → run-000e0ff2).
- **No template reaper.** Every teardown ends `same competition, DIFFERENT run — not
  touched`; the estate accumulated two engine-template generations plus goldens per
  competition (run-387a1ee8, run-64e33d5e, run-97d21c60, run-74c68412 — which even lists a
  surviving `tlaloc-red01 1580`).
- **`destroyed 0` + unreachable engine + rc=0** is recorded as a successful teardown
  (run-b359bda7).
- **`resources` is empty after successful phase-8 deploys** (run-c70db885, run-e7e5e1bf,
  run-07e71092) and `last_phase` over-reports (run-2cd2e47c: phase 8, no engine/team VMs).
  The estate document is not a reliable inventory — which is exactly what the dashboard's
  `live` state and the archive's liveness check consume.
- **The fire test misreads the scoreboard and blames the box**: `ValueError: unexpected
  payload: None` ×4, `down_detected=None restored=False healed=False`, with a fix text that
  blames web01's httpd while the same probe recorded `http=200` (run-1e99baac).
- **The scoring loop arrives PAUSED from the previous teardown and the run silently
  unpauses it**, which is what flips 5-9 "missing pins" to PASS mid-verify
  (run-1e6a775e, run-1e99baac) — the verify's verdict depends on a side effect of the fire
  test rather than on the range's state.
- **`injects : FAIL` carries no reason string** yet is the one gate refusing events
  estate-wide, on two different competitions (run-1e6a775e, run-1e99baac).
- **Template loss is not only the auto-reclaim**: both FULL destroys in one batch ran
  `Mode: FULL (templates destroyed)` and took `golden ×4` + `engine_template`
  (run-1c12fe61), so `known-issues: A failed deploy's reclaim throws away the templates it
  built` understates it — a deliberate full teardown does the same, and the run record
  carries no flag saying which policy ran.
- **vmids are recycled across competitions**: red01 vmid 3460 destroyed at 10.0.0.249
  (run-28e04d7c) was re-adopted 2½ h later as another competition's red01 at 10.0.0.245 —
  while the tag guard correctly refused a recycled `team1-web01` vmid 1852 in the same run.
- **The eleven-day blocker has an owner**: the orphan `quotient-engine` at vmid 1420 /
  10.0.0.252 that refused scrim-one-light deploys from 2026-11-12 to 2026-11-23 is recorded
  by `dashboard/runner.py:933-936` as **run-90f48b3a's leftover** — a deploy that failed at
  phase 3 in November and was never reclaimed. It is the strongest single reclaim target on
  the host (and it is why a default-IP deploy dies while a deploy that passes
  `--engine-mgmt-ip` succeeds 17 s later, run-f6176a71).
- **A capture path that raises twice still exits rc=0**: run-3abc35ab logs
  `TypeError: run_tree() got an unexpected keyword argument 'capture_output'` twice and a
  `tar: .: file changed as we read it`, then a retry files RED-TEAM.md and the run reports
  success — so a GREEN run's evidence can be a retry artifact.
- **`tlaloc-journal.log` is not scoped to the run**: on the GREEN run it documents a
  *different, earlier* invocation (`elapsed_min 209.0`, `cycles=0`, `impacts: 0` at 04:25)
  followed by this run's `Started tlaloc.service` at 04:55:39 and nothing after. No GREEN
  run in the estate has usable journal evidence; the collector needs a `--since`.
- **Restorations are not comparable across runs**: `--blue-watchdog` was enabled on
  run-3abc35ab only, so its 40 restorations cannot be compared with the 0–2 of runs without
  it (see §1's table, which therefore quotes ranges, not means).
- **`InsecureRequestWarning` per request** makes healthy runs 180 KB of log (run-3abc35ab)
  and buries errors.

---

## 4. Dashboard — the board cannot tell success from failure

1. **A scrim that scored 0 is stored `succeeded rc=0`.** The verdict lives only inside
   `evidence/<run>/test.json`; the board, `/api/runs` and every MCP consumer see success.
   Confirmed from the run side (agent-3: "every run's exit path ends `[dashboard]
   succeeded rc=0`"), the destroy side (run-6772d700, run-80eef5b6), and the dashboard
   side (run-83cdabc5's only row is `deploy succeeded` over three failed rounds).
2. **`error` is NULL in 104 of 105 failed rows** (`_finish` only sets it when the worker
   raises) and `stage` is empty for preflight refusals — so collision, HTTP-500 and
   red-band text exist only in `run.log`. This is the defect the summarizers reported most
   often (288 `[dashboard]` findings).
3. **A cancelled deploy reclaims nothing** and leaves infrastructure (run-1062d3da: 2.5 GB
   workspace, 9 team VMIDs + 3310 + 2 bridges held for ~2 h; run-f49df7ec: engine template
   + a `range-firewall.timer` asserting rules for a range that never started).
4. **Orphaned runs get a reason but no reclaim** (`orphaned: no worker after service
   restart`, run-425e6b8d) — leaving 2.8 GB and a live range that five scrims then reused.
5. **No submit-time validation or serialisation**: `--keep-templates` passed to a driver
   that has no such flag (run-4de523e2, rc=2); `teams: 2` on a 1-team comp
   (run-33d0ae39); three redeploys of one workspace in 9 minutes (run-dcdf2759,
   run-e533561c, run-d6ac5630); five verifies of one range in 34 minutes (run-9ecd3fc6 etc.);
   four starts + a destroy on one range in 54 minutes.
6. **Credential banners in `run.log`**: six confirmed successful deploys printed
   admin/scoring/inject/team/box credentials in cleartext (run-3ae49703, run-4f84acff,
   run-726b5e89, run-d60ae84a, run-ebbc1f3d, run-6b88102d/run-7ca90c31), plus a leak
   through an error tail (run-4203d941) and a corrupted argv where a password became the
   literal string `<redacted>` **inside the command line** (run-7e7b7d81).
7. **No engine-run-id column**: every workspace's `estate-state.json` carries an engine id
   (`run-aff5baca`, `run-166a1729`, …) absent from `dashboard.sqlite3`, so no run can be
   joined to its tags, VMs or evidence.
8. **`test.json` index writes `"comp": "comp"`** and four run dirs at the runs root have no
   DB row at all (`manual-flash`, `run-808cfc2c-run2`, `run-c5625d98-run5/run7`).
9. **Reclaim only exists on one code path, for one action.** `_finish` submits an
   auto-reclaim (`dashboard/runner.py:942-943`) and only when `action == "deploy"`
   (`:973-976`, and now as `--teams-only`); `reconcile_orphans` (`:234-255`) never reclaims.
   Consequences measured in the estate: a **crashed** deploy's row is closed `failed` at
   19:56:55 while its child keeps writing `run.log` until 21:32 — rc=NULL, no
   `[dashboard] … rc=` line, and a full live estate (engine 1278, 8 team boxes, red01 1661,
   sliver healthy) left unreclaimed (run-425e6b8d); a **scrim whose embedded deploy fails**
   reclaims nothing, leaving 8 team boxes + engine + red01 live behind a failed row
   (run-2cd2e47c, recovered only by two later resumes); and every failed `resume_deploy`
   left its range up — roster vmids 1470-1483 plus red01 1661 re-"adopted" on each attempt.
   That leftover is exactly why the eventual green resume worked. The estate document's
   empty `resources` list (§3) is not the only reason: the reclaim is simply not wired to
   these paths.
10. **Successive resumes of one workspace were submitted with alternating engine
   identity.** `run-2a86fd1f` refused in 1 s: "state was written by a deploy against another
   host (engine vmid 1000); this run targets … (engine vmid 1278)", and 15 minutes earlier
   `run-08266fee` was refused with the exact mirror ("state … 1278; this run targets … 1000").
   The queue derived a different engine identity per submit for one workspace.
11. **A run's DONE line points at a sibling workspace, not its own evidence.** Every
   completed scrim ends by naming `…/run-4e8b3eca/comp/.automated-tests/…` (or
   run-7ca90c31 / run-83cdabc5 / run-4f8dce5f) while the run's own durable copy is under
   `evidence/` — an operator following the printed path reads the workspace that may be
   destroyed, and the durable copy is the one that survived the archive.
12. **Evidence is attributed by workspace + engine run id, never by dashboard run id.**
   `comp/.automated-tests/` under run-425e6b8d holds sets `run-84c0e45d[-run2..run5]`, and
   the only verdict among them belongs to `run-fa766346` (rev `8c250cc`); run-2cd2e47c's dir
   holds set `run-808cfc2c-run2`, which is run-be6e9f6f's. Worse, a crashed deploy's
   `estate-state.json` is a *later* run's state (rewritten 01:36 by the teardown that logged
   "estate destroyed 12"), so reading `last_phase` from it — as the digests in this review
   did — can attribute one run's build progress to another.
13. **A run record can inherit another run's verdict.** Because scrims and destroys write
   into the range's *deploy* workspace, three deploy rows in the review carry a verdict
   produced by a later, different run on the same workspace: run-c70db885 (clean deploy) is
   labelled `FAILED RUN` from run-3f98122a's scrim, run-d64dd282 (C2 seed failure) carries
   `NO INTERACTION` from aborted run-55484d0c, and run-e60de9ce (phase-7 failure) carries
   `GREEN` from run-f5d82929. Any per-run verdict tally must key on the **evidence set's**
   `created_by.worktree`, not on the run dir it happens to sit in.

---

## 5. Competitions

- **`scrim-one-light`**: the misconfig does not survive cloning (`misconfig FAIL` twice
  in 12 minutes, run-883cc198/run-c6d0ab72) and a prepared redeploy cannot repair it;
  four fixed injects and a 6-box field.
- **`cde-2026`**: five gates can each refuse an event (misconfig, injects, services, pins,
  packet_creds) — run-fbe745f4 is the only `packet_creds` failure and names no detail;
  `CDE-2026` vs `cde-2026` id drift; `boxes.json` pins `base-fedora44-fix` in one
  workspace and `base-fedora44` in another on the same rev.
- **`tiny-linux`**: `lnx01-http` is a phantom pin — five verifies across three revs fail on
  exactly it while `services PASS`; verify on a held range can never pass.
- **`vyos-smoke`**: fw01's guest agent never answers (600 s timeout, twice) yet the
  redeploy reports success; remote access enabled without headscale.
- **`tiny-linux`**: its Compfile carries `portal 1` and no `remote_access 0` line (unlike
  every practice comp in its batch), so it inherits the headscale requirement and is
  refused in 2 s wherever the profile lacks the block (run-2ef8b94b).
- **`snap-trial` / `snap-trial-c2` / `sliver-practice-4box`**: too small for the gate shape
  (1 takedown, 0 restore-reactions repeatedly); one bad nakon pin
  (`attacker-authorized-keys` without `PUBLIC_KEY`/`USERNAME`) refused both snap-trial and
  scrim-one-light.
- **`splunk-scenario`**: 8-minute window, 3 takedowns, 0 blue cycles, `FAILED RUN` three
  times in 44 minutes.
- **1.3–2.8 GB per workspace** from frozen C2 payloads (~48 MB × 16) in `comp/red/intel/…`;
  reproducible, and the single biggest contributor to the 27 GB archive.

---

## 6. What I would do, in order

**Before the next rehearsal (days):**
1. Give clef a working key; add a preflight that asserts every blue/red model is served by
   the endpoint's `/v1/models` *before* any range work (run-7b0a0ed4 discovered it after
   a fire test).
2. Make the gate table window/field-aware, and refuse to score an impossible window.
3. Wipe `/var/lib/tlaloc` per attempt; stop the unit before capture; stop shipping
   credentials to `run.log`.
4. Store the scrim verdict on the run (`verdict`, `interaction_score`) and the reason in
   `error`; add `engine_run_id`.

**Before the next event (weeks):**
5. Fix c3rberus staging as one work item — pin its pip set, name the failing box in every
   message, print the IOC count (the `5/8` variant is the template), and make the
   fetch-source probe report what it requested.
6. Derive free vmid blocks and engine IPs from the node at submit; add a reclaim pass for
   orphans (`quotient-engine 1420`, `tlaloc-red01 1580`, template generations 1140/3440,
   1418/2546) and a `--reclaim-templates` teardown path — the dashboard already models
   `reclaimable_templates`.
7. Stop-then-tar, redaction that never touches argv, `--cycle-timeout` honoured.
8. Rehabilitate the dead loops: deterministic picker cooldowns, `lockout` policy, restore
   detection from the scoreboard.

**Deliberate decisions still open:** whether `--allow-gate-fail` should be used for
paperwork gates instead of refusing events; whether a `--keep-range` range is a supported
rehearsal mode at all, given how often it produced the T0 refusals; and whether two
competitions may share a vmid block (they currently do, and only the tag guard prevents a
cross-range destroy).

---

## 7. Evidence map

| file | what |
|---|---|
| `analysis/summaries/*.md` | 247 per-run summaries, GUIDE shape, each finding carrying its evidence path |
| `analysis/digests/*.md` | per-run digests (DB row, estate summary, first exceptions, log tail) the summaries were built on. **Caveat:** `make_digests.py`'s redaction regex over-matched for the first pass — `PASSWORD not set` became `PASSWORD=<redacted> set` in a few digest lines. The regex is fixed; the raw `run.log` was always correct and the summaries quote it. |
| `analysis/scrim-metrics.json` / `.csv` | 87 evidence sets, 31 scored: verdict, gates, takedowns, restore-reactions, blue cycles, restorations, injects, notebook, window cuts, duration. Values now come from INTERACTION.md's *score-components* line and the gate table (total restorations, not the first team's), and every path resolves inside `~/tez-run-archive` or the competitions repo after the move. |
| `analysis/failure-signatures.json` | 121 non-succeeded runs clustered into 76 signatures |
| `analysis/FINDINGS-LEDGER.md` | running ledger from the first batches, superseded by this document |
| `analysis/inventory.json` | the 247 run dirs: comp, action, state, rc, created, size, evidence |

---

## 8. Archive performed (2026-12-01 03:31 local)

- **246 of 247 run dirs moved** out of `~/tez-dashboard-data/runs/` into
  `~/tez-run-archive/<YYYY-MM-DD-of-creation>/<run-id>/` (27 GB, same filesystem, renames
  not copies). The one dir left in place is `run-84f36292`, the range the board still calls
  `live` (14 recorded resources, engine IP silent) — kept so nothing a future teardown needs
  moves underneath it. It also owns **red01 vmid 1160 at 10.0.0.245**, recorded under
  `estate.red` rather than `estate.resources`, so a reclaim must read both lists; its mgmt
  address 10.0.0.254 does not accept a TCP connection from the dashboard host (checked
  2026-12-01) and its VMs are stopped on the node. It must be retired by hand
  (`destroy-competition.py` from its own workspace) — the archive deliberately did not
  touch it.
- Written by `analysis/archive.py` (kept at `~/tez-run-archive/archive.py`), with
  `~/tez-run-archive/MANIFEST.json` mapping every old path to its new one.
- Paths rewritten in `dashboard.sqlite3` **after** stopping the service: `run_dir` (242),
  `log_path` (242), `params._destroy_comp_dir`/`comp_dir` (281), `range_retires.range_key`
  and `range_tokens.range_key` (15), so the board, `/api/runs/{id}/log`,
  `/api/runs/{id}/artifacts`, `/api/runs/{id}/diagnosis` and `/api/ranges` all read from the
  archive. Verified after restart: health `ok`, 243 runs listed, 55 ranges
  (34 retired / 20 failed / 1 live), an archived run's log and evidence served correctly,
  and the live range's inventory still resolving.
- A pre-move database backup is at
  `~/tez-run-archive-db-backup-20261201-0331.sqlite3`.
- Nothing was deleted. The empty-ish per-date folders hold every original workspace, including
  the four dirs that never had a DB row (`manual-flash`, `run-808cfc2c-run2`,
  `run-c5625d98-run5/run7`).

---

## 11. Implementation status (2026-12-02)

Landed and pushed — dashboard `main` (two commits) and engine branch `fix/scrim-gate-truth`
(pushed; open a PR/squash to main before a rehearsal pins it).

**Works, with tests green:** dashboard `326 passed, 18 skipped` under `.venv/bin/python`;
engine `1487 passed, 1 skipped` on `fix/scrim-gate-truth`; web `112 passed` (`npm test`).

- **0.1** suite green; `tests/conftest.py` refuses a wrong interpreter with one message and
  `requirements-dev.txt` records the test deps. The 28 "failures" were `/usr/bin/python3`
  missing `websocket`, not code.
- **A1** verdict columns + `dashboard/evidence.py` attribution by launching worktree;
  `_finish` records it; `run_view`/API/MCP expose it; history backfilled (26 runs: e.g.
  run-4b0989f2 `NO INTERACTION`, run-3abc35ab `GREEN 128`, run-c1cabbd9 `failed` + `GREEN 127`).
  run-d64dd282 correctly gets none (its set belongs to run-55484d0c).
- **A2** failed runs derive a redacted cause from their own log. **A3** reclaim covers
  cancelled deploys, scrims that ran their own deploy, and orphans — ownership-gated, with
  `keep_range` preserved. **A4** scrim↔range-writer refusal, double-start refusal (clock
  state), **A5** resume/destroy-flag and from-phase validation, **A6** log secret scrub (test
  proves `password policy` survives while a real password is replaced), **A7** verdict chip on
  the run page and a Verdict column in the runs list, **A8** `verdict_not_green` and
  `cancelled_may_have_left_vms` diagnosis rules.
- **0.2** `dashboard.retention --relocate` (dry-run, live guard, path rewrite, manifest,
  idempotent) with `analysis/archive.py` reduced to a wrapper; dry run today: 0 to move,
  `run-84f36292` kept as live.
- **B1–B3, B7** window calibration (cadence gates n/a + `window_affordable` FAIL), no-event
  sets are FAILED RUN and unscored, `snapshot_coverage` FAIL instead of 0 restorations,
  `verdict.json` written beside INTERACTION.md. **B4** restore-reactions count any takedown
  within 15 min of a restore (greedy one-to-one). **B5** tactics that cannot move a pin are
  listed as attempted, not scored. Replay (`analysis/replay_gates.py`) over the archive shows
  the intended changes: run-c0f795c7 and run-ae9e50c8 `NO INTERACTION → FAILED RUN` (no event),
  run-4d86028c-run5 `FAILED RUN → NOT READY` (window named), every 8-minute set carrying
  `window_affordable`/`snapshot_coverage` reasons, and the three GREENs staying GREEN where
  their window affords the cycles.

**Deliberately not done yet (needs a rehearsal to validate):** B6's attribution *gate*
(pins-down-without-a-takedown is reported, not gated, until event labels and pin names share a
vocabulary); C (tlaloc clef/θ/loops/lockout/report — needs a dry-run scrim to prove), D (engine
c3rberus/resize/fire-test/banner/teardown — needs a deploy), E (competition lint and the
per-comp fixes), and 0.3/0.4 (node reclaim and retiring `run-84f36292`) because they destroy
infrastructure and should be run with the operator watching.

**Next step in one line:** cut a rehearsal from `fix/scrim-gate-truth` pinned at ≥ 90 minutes /
2 teams to validate C/D before touching E.

**Twin session observed while finishing (03:19 local):** another session launched
`run-agent-scrim.py --competition scrim-one-light --comp-dir …/run-84f36292/comp --skip-deploy
--keep-range` (run dirs `manual-20261202-031442/031702/031936` appeared beside the live range).
That is why `0.4` was **not** run: `run-84f36292` is the workspace a concurrent scrim is using,
so retiring it now would pull the range out from under them. `0.3` (`reclaim.py --plan`) also
stays for a quiet window — and the workspace's own `manual-*` dirs will need the same review
before any relocate. One engine golden test (`test_golden_dc_contract.py`, unrelated to
scrim_report) failed once at 03:20 during that scrim and then passed 2/2 in isolation; it does
not touch the files in this branch, and the suite is green when no scrim is live.

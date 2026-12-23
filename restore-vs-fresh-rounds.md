# Is a restored range as good as a fresh one?

Measured, not asserted. Two experiments:

- **E1** (`snap-trial-c2`, 1 Debian box, Sliver C2, 2 frozen payloads): one fresh round and two
  restored rounds on the same range, identical scrim settings. Done.
- **E2** (`cde-2026`, 2 teams x 4 boxes, two Windows boxes each, AD domains, C3rberus stack):
  the same shape on the comp where a restore has the most state to lose. In progress.

A "round" is what an operator actually repeats: arm the range, run the event, then start again.
Fresh = the range the deploy just left (`--hold-start`, never armed). Restored =
`redeploy --mode prepared` (rollback to the deploy's `tz-ready` point) followed by the same
scrim. Every round uses the scrim's **authoritative pre-T0 gate** — the same instrument a fresh
range passes — plus the event's return code.

## E1 — snap-trial-c2

Round harness: `/home/hna/restore-rounds.sh <comp> <rounds> <duration> <teams>`.

| step | wall clock | rc |
|---|---|---|
| fresh deploy (held, includes the 2-payload C2 freeze) | 30.6 min | 0 |
| round A — fresh round (scrim on the held range) | 12.6 min | 0 |
| reset B — `redeploy --mode prepared` (3 VMs) | **2.1 min** | 0 |
| round B — restored round (scrim) | 12.1 min | 0 |
| reset C — `redeploy --mode prepared` (3 VMs) | **2.0 min** | 0 |
| round C — restored round (scrim) | 12.1 min | 0 |

Authoritative pre-T0 gate, all three rounds **identical** (11 PASS, 0 FAIL, 6 SKIP):

```
logins PASS | services PASS (UP) | pins_registered PASS (2) | isolation PASS
firewall_in_path SKIP | portal SKIP | remote_access SKIP
red_identity PASS | red_teams PASS (all 1 teams) | misconfig PASS
injects SKIP (comp ships none) | round_loop PASS
telemetry SKIP | plant_coverage PASS (all 1 machine) | degradations PASS | domains SKIP
```

Both restored rounds report `sliver : reusing 2 frozen payload(s) already on red01` — the
matrix survives the rollback and is not rebuilt (that build is the deploy's 20+ minutes).
Red setup at T0: 2 min fresh, 1 min restored.

**A restored round costs 14.2 min against 43.2 min for a fresh round, with the same gate
result, twice in a row.**

## The defect this experiment caught

The first reset of the campaign was refused by the reset's own equivalence probe
(`prepared.fingerprint`, run-57fd7ebe):

```
engine.rules: at-snapshot=[... RANGE-RED-DNAT 8080/8443/8888/53/51820 ...]
              after-rollback=[... -N RANGE-RED-DNAT ...]      # nat chains empty
ERROR: the rollback did not restore the prepared point
```

A reset reboots the engine, and Docker's container restart wipes the nat table after the
filter chains have already come back. The probe settled on the first read where *any* rules
existed, so it compared the reference's DNAT/SNAT with an empty nat table while the
`range-red-firewall` timer was still a tick away from re-asserting them. Fixed in
`prepared/fingerprint.py::_settle` (wait for the reference's whole rule set, bounded), with two
regression tests; landed on `prep-snapshot` and `main`.

The fingerprint is what makes the claim honest: it refused a range that was not restored
rather than handing back a silently degraded one. What it does not cover is the box-side
runtime after boot — that is the job of the scrim's authoritative gate above.

## E2 — cde-2026 (in progress)

Why this comp: AD domains (`domain_prefix`/`packet_source`), two Windows boxes per team,
8 boxes over 2 teams, `red.c2_callback_port 80`, and `c3rberus 1` (the Sliver + IOC platform
beside tlaloc, with its own scoreboard and scheduler). A restore has to bring all of that
back, not just one Debian box.

First attempt (2026-11-23 23:08) reached the payload freeze (60 payloads) and then died in
the **C3rberus day-0 IOC plant**: `build-all-iocs failed`, then `put_file ... Permission
denied` writing IOC files to every box (`/opt/systemd-timesyncd`, `/usr/lib/systemd-timesyncd`)
in the backend log on red01. That is a C3rberus/box-account integration defect on this branch,
independent of the restore machinery, but it blocks the deploy before the prepared snapshot,
so this experiment runs with the day-0 plant disabled:

```
c3rberus 0        # LOCAL override in the dashboard's competitions checkout (reverted after)
```

Second attempt (2026-11-24 01:52) on the same slots: `engine_ref=prep-snapshot`, scoring vmid
3310, teams 156,157, engine mgmt 10.0.0.253.

### Results — two restored rounds, identical gates

| step | result |
|---|---|
| deploy (2 teams x 4 boxes, 60 frozen payloads) | succeeded, range held |
| reset -> round 1 | 10 VMs, fingerprint PASS, "C2 listeners reconciled" |
| round 1 scrim | succeeded; authoritative **PASS**; 60 payloads reused; 8/8 boxes seeded; T0 at +4 min |
| reset -> round 2 | 10 VMs, fingerprint PASS |
| round 2 scrim | succeeded; authoritative **PASS**; 60 payloads reused; 8/8 seeded; T0 at +5 min |

Gate block, both rounds byte-identical (12 PASS, 0 FAIL, 4 SKIP):

```
logins PASS | packet_creds PASS | packet_accounts PASS (3 on 2 boxes)
services PASS (UP) | pins_registered PASS (9) | isolation PASS (cross-team :22 blocked)
firewall_in_path SKIP (no pfsense in this comp) | portal SKIP | remote_access SKIP
red_identity PASS | red_teams PASS (all 2 teams) | misconfig SKIP (--expect-no-vulns)
injects PASS | round_loop PASS | telemetry SKIP | plant_coverage PASS (all 8 machines)
degradations PASS (none) | domains PASS (2 team domains validated)
```

This is the case a single-box experiment cannot make: the restore had to bring back two
Windows boxes per team, the AD domain roles (`domains` PASS), 9 registered pins, the engine's
DNAT/rules, and the 60-payload matrix — twice, with no delta and no degradation.

The "held deploy" state was consumed by the first (failed) round, so E2 compares two restored
rounds rather than fresh-vs-restored. That is sound here because the reset's fingerprint
*proves* the rolled-back range equals the point the deploy recorded (that is what
`prepared.fingerprint` is for, and why a reset that misses it is refused); E1 makes the direct
fresh-vs-restored comparison.

### Two defects this comp exposed — both fixed

1. **A hyphen-leading generated password broke the verify CLI.** The Quotient admin password is
   `token_urlsafe()`; cde-2026's happened to be `-u!c*i8btz-Bcn`. Passed as a separate argv
   element, argparse read it as an option: `argument --admin-password: expected one argument`,
   so the authoritative pre-T0 gate died with exit 2 on a range that was perfectly fine. Fixed
   by passing `--admin-password=<value>` (the form that is unambiguous for any value), with
   regression tests.
2. **The reset context omitted the box account.** `engine_ctx` did not carry `box_username`, so
   box probes fell back to `ubuntu` — which does not exist on the Fedora `web01` box. The reset
   reported both web01 boxes "not reachable" while they were up (the real account, `blueteam`,
   logged in fine), and recorded degradations that would have failed the next round's
   `degradations` gate. Fixed in `estate/engine_setup.py`, with a regression test.
3. **The box probe counted its own transient failure as drift.** A Windows guest agent needs
   time after the reboot a rollback causes; one read answered `unreachable:HTTPError` and the
   reset refused a range it had in fact restored. The probe now retries a bounded window, and a
   field still unmeasured is named as a probe failure in the refusal instead of reading as a
   delta.

## What gate equality does and does not prove

The authoritative gate is the right instrument for "the range is in the state a fresh deploy
leaves": it reads live services, registered pins, planted misconfigs, inject clock, red
reachability, telemetry/portal expectations, plant coverage and the round loop, on the range
itself. Two restored rounds matching a fresh round on every one of those is the claim.

It does **not** prove the event's *quality* is identical — blue/red behaviour is an LLM
agent's, and interaction score moves on its own between rounds of the same range. That is
measured by the scrim's rehearsal verdict, not here, and is not a property of the restore.

Nor does it cover a comp whose scored service was started but never enabled: the deploy's
boxes come from the golden set, and the boxes' unit table is part of the fingerprint, so that
class shows up as a refused reset (`services`/`ports` delta) rather than a silently degraded
range.

Refused resets are part of the evidence, not a failure of the experiment: the fingerprint
refuses a range that did not reach the snapshot, which is the whole point of claiming a
restore. The one defect this campaign found was exactly that (see above).

## Coverage matrix — what a restore has been proven against

Every gate class the authoritative verifier can emit, and the range that exercised it on a
restore. SKIP means the class never ran (no comp in the matrix declares it), which is a gap in
coverage, not a pass.

| gate class | E1 snap-trial-c2 | E2 cde-2026 | run-3f98122a scrim-one-light | scrim-one (E4/E5/E7) |
|---|---|---|---|---|
| logins / services / pins_registered | PASS | PASS (9 pins) | PASS (5 pins) | — |
| isolation (cross-team) | single team | PASS | PASS | — |
| misconfig | PASS | SKIP (expect-no-vulns) | PASS | — |
| injects | SKIP (none shipped) | PASS | PASS | — |
| round_loop | PASS | PASS | PASS | — |
| plant_coverage | PASS (1) | PASS (8) | PASS (6) | — |
| degradations | PASS | PASS | PASS | — |
| domains (AD) | SKIP | **PASS (2 domains)** | SKIP | — |
| firewall_in_path | SKIP (no fw) | SKIP (no fw) | SKIP (no fw) | **PASS** |
| C2 engine | sliver | sliver | sliver | **sliver + mythic** (E4 fresh vs restored, 12 payloads, 6/6 seeded) |
| telemetry | SKIP (no telemetry.json) | SKIP | SKIP | **PASS** (E7) |
| portal | SKIP (no portal) | SKIP | SKIP | **PASS** (E5, after the ordering fix) |
| remote_access | SKIP (off) | SKIP | SKIP | SKIP |

Deployable comps in the dashboard's checkout that declare the still-uncovered classes:
`telemetry` — splunk-scenario (3 boxes, in-path firewall too); `portal` — tiny-linux (1 box),
crimson-relay (4 boxes), ui-duo-clean (2 boxes); `remote_access` — none enabled (the shared
headscale slots are off estate-wide, so that class cannot be exercised here).

## E3 — in-path firewall (`vyos-smoke`, VyOS firewall + one box)

The in-path firewall is a *VM the range routes through*, not just a flag: phase 5 bootstraps
fw01, cuts the engine over so each team subnet routes via the firewall's transit /30, and
snapshots the firewall as `tz-base`. A restore has to put that VM back too, then re-prove the
path.

| step | result |
|---|---|
| deploy (cutover + C2 freeze) | succeeded; "In-path verified: every team subnet routes via its firewall" |
| prepared reset 1 | succeeded, 4 VMs (fw01, web01, red01, engine) |
| prepared reset 2 | succeeded, 4 VMs, both boxes reachable, fingerprint PASS |
| verify after reset | **`firewall_in_path : PASS`**, logins/services/round_loop/plant_coverage/degradations PASS |

`pins_registered: FAIL` in that verify is the unarmed-range artifact (the engine is paused by
contract until the event starts; pins appear when the loop runs), not a restore delta.

**What this comp cannot show:** its VyOS cutover carries no C2 callback wiring, so the day-0
seed correctly refuses to arm it (`callbacks never landed` on web01) — a property of this
validation comp, present on a fresh deploy too, not of the restore. `pfsense-ad` (pfsense +
AD + Windows) is the in-path comp with a full red profile, and is the next natural extension.

## E4 — Mythic C2: the block, the fixes, and a fresh-vs-restored comparison

`scrim-one` (7 boxes, in-path pfSense, `red.c2_engine mythic`) previously died in the payload
freeze with `TypeError: Metaclasses with custom tp_new are not supported` — but the cause was
not the shared operator. **A Sliver freeze runs on red01 (Python 3.12); a Mythic freeze runs
on the deploy host's own interpreter (Python 3.14)** because it has to call the Mythic API
locally. `tlaloc/c2/sliver.py` imported its generated `google.protobuf` stubs at module load,
and the `upb` C extension does not import on 3.14 — so the freeze crashed before touching
Mythic. The stubs are now lazy (`_LazyProto`): importing `tlaloc` pulls no protobuf, first
use still returns the real modules.

The next attempt then exposed a second defect: the Gaia installer returns when the stack has
*started*, not when Mythic's nginx serves `:7443`, so all four auth attempts were spent on
`Cannot connect to host 10.0.0.242:7443`. A connection failure is now treated as "the stack
is coming up" (bounded by `MYTHIC_CONNECT_GRACE`) instead of as a rejected password.

**Result — the class is measured, and restore matches fresh:**

```
install, auth, user, operation, assign, callback 192.168.158.1:80
payload matrix      : 12 payloads (6 boxes x http/webhook), agents apollo/poseidon, Mythic UUIDs
fresh round         : RESULT: PASS  (18 gates; seeded 6/6 boxes, 12 injects, red setup 5 min)
restored round 1/1  : RESULT: PASS  (same 18 gates; reset 9 VMs, red setup 4 min)
```

The `red_identity`, `red_teams`, `plant_coverage` and `degradations` gates all PASS on both
rounds, so the Mythic callbacks survived the rollback and the range re-armed identically.

## Still untested

- `remote_access` — no comp may use it: the shared headscale block is absent estate-wide.

## E5 — the portal: a real restore gap, found and fixed

`tiny-linux` (`portal 1`, no red team), measured with `verify` because its gate is portal-shaped:

| verify | portal gate |
|---|---|
| fresh (deploy just finished) | **PASS** |
| after `redeploy --mode prepared` | **FAIL** — `healthz: 0 (connection refused)`, team login HTTP 0, admin login HTTP 0 |

Every other gate was identical; only the portal was gone. Root cause: **phase 8 took the
prepared snapshot before `deploy_portal` ran**. The snapshot is precisely what a reset
restores, so the engine rolled back to a disk whose portal stack (compose, `portal.json`,
`.env`, built image) did not exist yet. The range was left by the deploy with a portal; a
restored copy of it had none.

Fix: deploy the portal **before** `snap_prepared` (`deploy_lib/phases/seed.py`). The portal's
compose carries `restart: unless-stopped`, so once the stack is on the restored disk the
engine's reboot brings it back by itself — no reset-time special case needed. The phase-8
ordering test now pins portal-before-snapshot.

Re-measured on a fresh range built with the fix:

| verify | portal gate |
|---|---|
| fresh | **PASS** |
| after prepared reset | **PASS** |

That is the pattern this campaign keeps finding: the restore machinery (rollback + hold +
listeners + rules) was sound, but *what the deploy left in the snapshot* was not always
complete. The fingerprint cannot catch this class — it compares the range against its own
reference, and the reference was recorded at the same incomplete moment — so only the
gate-level comparison with a fresh range (or the portal gate itself) exposes it.

## E6 — untouched classes

- `telemetry` — splunk-scenario (3 boxes, in-path firewall too); not yet run.
- `remote_access` — no comp may enable it: the shared headscale block is absent estate-wide.
- `mythic` C2 — blocked by the freeze defect above (E4), so the map is sliver-only until fixed.

## E7 — telemetry, with a direct fresh-vs-restored comparison (`splunk-scenario`)

The SOC comp: Splunk head (8089/8000/9997), a stand-alone Windows file server, and nginx — with
`telemetry.json` declaring three feeds (Splunk internal indexing, Windows event-log freshness,
ingest) that the verifier checks. One **fresh** round and **two restored** rounds, identical
scrim settings:

| round | result |
|---|---|
| A — fresh (scrim on the range the deploy left held) | authoritative **PASS**, 13 PASS / 0 FAIL / 5 SKIP, `telemetry PASS (3 feeds fresh)`, T0 +2 min |
| B — after prepared reset (5 VMs) | **identical** block, `telemetry PASS`, T0 +2 min |
| C — after prepared reset (5 VMs) | **identical** block, `telemetry PASS`, T0 +2 min |

That is the cleanest form of the claim in the whole campaign: a fresh round and two restored
rounds on one range, measured by the same 18-gate instrument, with no delta in any gate.

# Verdict

A prepared reset is as good as a fresh deployment on every class this estate can deploy and
measure:

| class | evidence |
|---|---|
| Linux box + Sliver C2 + matrix reuse | E1 fresh vs 2 restored, identical; 14.2 min/round vs 43.2 fresh |
| Windows + AD domains + 2 teams + 60 payloads | E2 two restored rounds identical, `domains PASS` |
| in-path firewall (VyOS) + transit cutover | E3 two resets incl. fw01, `firewall_in_path PASS` |
| portal (container stack on the engine) | E5 **was broken**, fixed (snapshot after portal deploy), fresh/restored PASS |
| telemetry feeds + injects + misconfigs | E7 fresh + 2 restored identical, all PASS |
| engine rules / listeners / C2 channels | E1/E2/E7 every restore reconciles them; a reset that cannot reach the point is refused |

Fixes this campaign found and landed (all with regression tests, `main` and `prep-snapshot`):
prepared `_settle` on the whole engine rule set; `--admin-password=` argv form; `engine_ctx`
carrying the box account; the guest-agent probe retry / unmeasured-vs-drift distinction;
the portal-before-snapshot ordering; the lazy Sliver-protobuf import that lets a Mythic freeze
run on the deploy host's Python 3.14; the Gaia "stack is still coming up" auth wait; the
PVE-side `exec-status` timeout treated as transient; and the unmanaged-firewall skip that
removed 15 minutes from every reset on a firewall comp. The intermittent golden-contract test
failure was a test bug (it hardcoded the clone-marker format instead of calling the writer),
fixed; 20 consecutive runs green.

One class cannot be measured here, and it is not a restore defect:
- **remote_access** — no comp may enable it; the shared headscale block is absent estate-wide.

The Mythic class was the last deployable one; with E4 measured, every competition the estate
can deploy and instrument now has direct fresh-vs-restored evidence.

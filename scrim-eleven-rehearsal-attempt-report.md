# Scrim eleven — the night's rehearsal attempt: six deploys, no event, and what it proved

_2026-12-07. Driver host `10.0.0.143`; competition `sliver-practice-4box`; engine
`fix/scrim-gate-truth` @ `2cf45f0` (later found to be 56 commits behind `origin/main`); blue
`qwen3.8-flash-next` via `https://litellm.dawgsec.com/v1`; red tlaloc + clef; node `proxmox` on the
realm (.150). Evidence: `.night/evidence/`._

## The bottom line

**No red/blue event ran.** The first launch died on a bug in my own launcher; six further attempts
each hit a different engine or estate defect; the one that finally deployed was stopped at phase 3
when I found the branch it was testing is five days stale. The range was then destroyed and the
estate verified clean.

So there is **no verdict, no lane measurement, no cycle count, no gate table** in this report, and
none should be inferred from it. What it does contain is measured and usable:

- the endpoint's concurrency behaviour, measured request-level (8 slots confirmed, and what
  overspending them does);
- a corrected audit of which competitions can deploy on this estate (20 of 32 on current `main`,
  not the 7 I first reported from the stale branch);
- fourteen findings with evidence (F1-F14), including one live containment hole in the blue sandbox
  that only affects manual runs;
- the concrete numbers needed to choose tonight's field size.

## What was run, in order

| # | time | what refused / died | evidence |
|---|---|---|---|
| 1 | ~04:56 | launcher: `ln: vendor/nakon/nakon: cannot overwrite directory` — `ln -sfn` onto a real directory dropped the link *inside* it | job output |
| 2 | 11:02 | `no tagged template on the cluster: base-debian13-lite-fix` | `01-…` (F1) |
| 3 | 11:05 | `static engine mgmt IP 10.0.0.251 is already answered by a running guest (4200)` | `04-…110918` (F4) |
| 4 | 11:09 | same for `.253`, answered by co-tenant `270 (hermes-desktop)` | `04-…110458` (F4) |
| 5 | 11:11 | `nakon: error: unrecognized arguments: --boxes-json …` | `01-deploy-nakon-argparse-failure.log` (F2) |
| 6 | 11:37 | `cloud-init on 10.0.0.231 still running after 600s` (twice: 11:50, 12:08) | `02-deploy-cloudinit-600s-failure.log` (F5) |
| 7 | 12:09 | resume accepted; reached **phase 3 of 8** (engine up, goldens building); stopped by me at 12:59 | `07-watch.log` |

Attempt 7 was the first real deploy progress: engine `1900` running, engine template `2040` built,
four goldens building, four bridges created — 23 GiB allocated. It was stopped because
`origin/main` had moved 56 commits ahead while it built, including a commit whose fix is exactly
what attempt 2 refused on (F1). Letting it finish would have produced a 2.5-hour event measured
against five-day-old code.

## The endpoint: 8 slots is real, and overspending degrades silently

Measured before the event, before any blue cycle existed (`.night/slot-probe.py`): N identical
220-token completions at temperature 0 against `qwen3.8-flash-next`.

| N in flight | ok | failed | wall | median | p95 | aggregate tok/s |
|-|-|-|-|-|-|-|
| 1 | 1 | 0 | 7.1 s | 7.1 s | 7.1 s | 23.9 |
| 4 | 4 | 0 | 10.8 s | 10.7 s | 10.8 s | 62.4 |
| 8 | 8 | 0 | 14.6 s | 13.7 s | 14.6 s | **97.4** |
| 12 | 12 | 0 | 24.9 s | 15.0 s | **24.9 s** | 87.3 |

Three conclusions:

1. **Eight is real.** 1→8 scales throughput 4.1× with latency merely doubling; the response's
   `system_fingerprint` is vLLM 0.33.
2. **Past capacity the failure mode is latency, not rejection.** At N=12 nothing 429s, nothing is
   refused — aggregate throughput *falls* and p95 doubles. In a scrim that is the worst shape:
   `--blue-concurrency` set above what the endpoint affords does not error, it makes every cycle
   slower, and a cycle that overruns `--cycle-timeout` is recorded as a blue **timeout** and
   counted against a gate. Overspending slots therefore looks like a blue-team performance problem.
3. **Concurrency costs per-lane latency.** One request took 7.1 s alone, 13.7 s with seven peers.
   Four lanes do not buy four times the work of one lane.

Caveat: these are 220-token completions; an agent cycle generates for minutes, so the saturation
point for the event's own mix is at or below 8. The event-level lane measurement was never taken
because the event never started.

## Findings

Status marks: **live** (reproduces now), **fixed-on-main** (main already contains the fix, this
branch predates it), **open** (real, unfixed anywhere).

### F1 — the rehearsal branch is 56 commits behind `main`, and `main` already fixed the first blocker · open (process)

`git rev-list --count HEAD..origin/main` on `fix/scrim-gate-truth` = **56**. `origin/main` gained
`51f47a3` ("resolve Proxmox template names per node") at **10:55 today**, whose
`golden/golden_target_ops.py::resolve_template_name` maps `base-ubuntu24.04-fix` ↔
`base-ubuntu24.04` and `base-debian13-lite-fix` ↔ `base-debian13-lite` against the node's own
inventory.

Re-running the corpus audit through that resolver changes the answer completely — 20 of 32
competitions deployable, against 7 when I ran it from the branch:

```
branch (no resolver):  cde-2026, rocky-ad-smoke, sliver-ftp-2box, sliver-practice-4box,
                       snap-trial, snap-trial-c2, splunk-scenario            (7)
main (resolver):       + agent-scrim, choc-bake-test, coatl-4box, hsval-20261008,
                       iso-a-20261012, practice-4box-2026-09, same-type-2box,
                       scale8-scrim-2026-10-01, scrim-one, tdred-2026, tiny-linux,
                       ui-duo-clean, vyos-smoke                              (20)
```

This includes **`scale8-scrim-2026-10-01`, the eight-team field** — so the 8-lane question is
answerable on main, and was unanswerable on the branch.

The process defect: `analysis/ACTION-PLAN.md` §11 said "open a PR/squash to main before a
rehearsal pins it", and `AGENTS.md` says a practice run cuts a **new worktree off `main`**. This
run did neither — it drove a five-day-old branch from a shared checkout, spent its first two hours
rediscovering an already-fixed estate bug, and produced an audit that mis-described the estate.
Evidence: `.night/evidence/08-corpus-deployability-on-main.txt`.

### F2 — a stale `vendor/nakon` makes every deploy refuse, and blames the competition's pins · live

`tezcatlipoca-engine/vendor/nakon` was a real directory holding an `2026-10-25` clone (`dde7699`),
not the symlink the tooling installs. `infra/gates.py::catalog_gate` runs

```
python -m nakon catalog check --boxes-json … --box-services … --box-vulns …
```

and that October CLI knows none of `--boxes-json/--box-services/--box-vulns`: argparse exits 2,
and the gate reports

```
ERROR: nakon catalog check reported errors for this competition's pins — fix or trim
box_vulns.json/box_services.json before deploying (details above).
```

which points at the definitions while the defect is the tool tree. `NAKON_DIR` is
checkout-relative, so the tool's age is a property of the directory the driver happens to run
from. A dashboard run is safe (the runner installs a per-worktree symlink) and
`tools/scrim-run.py` is safe (`slot.unlink()` then `symlink_to`, and a fresh worktree has no
`vendor/`); reusing an installed checkout is not — which is exactly what a manual run on this host
did for six weeks unnoticed, because nothing else called a flag that new.

Fix: `catalog_gate` should first prove the tool answers (`catalog check --help`), and refuse with
"vendored nakon predates the gate (no `--boxes-json`)". The stale tree was removed and
`vendor/nakon` now points at the Dec-4 checkout; evidence
`.night/evidence/01-deploy-nakon-argparse-failure.log`.

### F3 — `--red-vmid` / `--red-ip` are accepted and never reach the deploy · live

`scrim/cli.py` advertises both. `args.red_vmid` is read only by `scrim/test_folder.py:91` (the
evidence folder's label) and `args.red_ip` only by `scrim/red_tunnel.py:92` (the LLM tunnel). The
deploy takes its values from the Compfile pin first (`red/red01_ops.py::red01_vmid_override`,
`red01_ip_for`), so on a comp that pins red01 the flags do nothing:

```
ERROR: red01 vmid 2680 is already occupied by vmid 2680 (tlaloc-red01 on proxmox) — it belongs
to another run of this competition (tags: comp-sliver-practice-4box;run-0efc2f59).
```

…while `--red-vmid 2060 --red-ip 10.0.0.243` sat in argv. Consequence: **a competition that pins
red01 cannot be run as a second concurrent range** from the CLI or the dashboard, which is the case
the README's "two ranges of one competition" paragraph promises. Also `test_folder` labels the
evidence with the flag value, so an artifact can name a red01 the run never used.
Fix: feed the flags into the plan above the Compfile. Evidence
`.night/evidence/05-111107-red01-pin-refusal.log`.

### F4 — the engine management band holds four ranges and the estate already has four · live

`common/constants.py:26`: `ENGINE_MGMT_BAND = ("10.0.0.251", "10.0.0.254")` — four addresses, while
the node catalog declares `max_teams: 8`. Live engines held `.254`, `.252`, `.251` and a co-tenant
VM held `.253`. The refusals name the taker but not a free value, although `select_engine_ip` has
just computed the band's occupancy:

```
ERROR: static engine mgmt IP 10.0.0.253 is already answered by a running guest
(270 (hermes-desktop on proxmox)). Pick another TEZ_ENGINE_MGMT_IP (or set it to '' for DHCP).
```

Two sub-defects: the "names a free value" behaviour that shipped for team blocks
(`infra/collisions.py::_free_team_block`) was never wired into the mgmt-IP gate; and "set it to ''
for DHCP" cannot be expressed through the dashboard, which forwards the flag only when non-empty
(`dashboard/runner.py` scrim flag list). This run used `.231`, outside the band, by hand.
Evidence `.night/evidence/04-night-20261207-110918-mgmt-ip-refusal.log`.

### F5 — the cloud-init settle budget is run-host env, and the default guarantees failure · live

`guests/box_settle_ops.py`: `_CLOUD_INIT_TIMEOUT = int(os.environ.get("TEZ_BOX_CLOUD_INIT_TIMEOUT", "600"))`.

The dashboard CT sets it to **1500**; the dev host set nothing, so a manual run got 600. Measured
on this node: engine template boot 16:39:04, `cloud-init status: running` (mid `apt-get
dist-upgrade`, needrestart bouncing sshd — several status probes could not even connect), `status:
done` **16:55:56 ≈ 17 min**. The deploy refused at 600 s twice with

```
RuntimeError: cloud-init on 10.0.0.231 still running after 600s — refusing to open the build
session against a box whose boot-time package_upgrade can bounce sshd mid-build
```

which reads as a hung box. The same deploy succeeds through the queue because the CT overrides the
default. Fix: make the estate's measured budget the default, and record the budget in force in
`run.json` so a post-mortem can distinguish slow from stuck. Resuming with
`TEZ_BOX_CLOUD_INIT_TIMEOUT=1800` got through phase 2. Evidence
`.night/evidence/02-deploy-cloudinit-600s-failure.log`.

### F6 — RAM caps the field, and preflight checks disk but not memory · live

At launch: `used 199/252 GiB, available 53 GiB` with three other ranges live, against
`sliver-practice-4box` at 12 GiB/team — a 4-team field needed ~56 GiB steady-state on paper, which
is why the plan was cut to 3 teams. Preflight prints `datastore 'hdd' 967 GB free vs ~720 GB
needed` and says nothing about memory; `grep -rn "memory" infra/ deploy_lib/ guests/ estate/`
finds no availability test, so the first honest signal would be clones failing to start mid-phase-4,
~40 minutes in.

The field-size arithmetic that this *should* print, per team:

| competition | boxes | per team | 4 teams | 6 | 8 |
|-|-|-|-|-|-|
| `scale8-scrim-2026-10-01` | 5 | 12.0 GiB | 48 | 72 | 96 |
| `sliver-practice-4box` | 4 | 12.0 GiB | 48 | 72 | 96 |
| `agent-scrim` | 5 | 14.0 GiB | 56 | 84 | 112 |
| `scrim-one` | 7 | 26.0 GiB | 104 | 156 | 208 |

With the range destroyed the node reports **91 GiB available** (plus engine ~4 and red01 ~4, and a
transient ~15 GiB of goldens during build): **4 teams fit now, 6 are marginal, 8 need the
co-tenant guest load (~140 GiB of untagged workshop VMs) to leave.** That single number — not the
concurrency flag — is what chooses the field. Fix: sum the field's `maxmem` against the node's
`available` in preflight and let the refusal name the largest team count that fits.

### F7 — an aborted deploy holds its slot reservations for six hours · live

`infra/reservations.py`: `TTL = 6 * 3600`, release only on the exit path. A SIGTERMed run held 26
vmid reservations and three bridges while owning one VM, and the next deploy refused with:

```
ERROR: preflight refused: vmid collisions: [1900, 2040, 2050 …]; bridge collisions:
[vmbr200, vmbr201, vmbr202] — another deploy running on this host reserved them:
…/night-20261207-112249/comp (run run-b3a9ce56). Wait for that run to finish (or destroy it)
```

The advice cannot be followed: the "running" deploy is a dead process and the estate holds nothing.
Fix: release on SIGTERM/SIGINT; carry `pid`+`host` so a refusal can say whether the owner is
alive; drop entries whose vmid no longer exists. Evidence
`.night/evidence/06-113546-slot-reservation-refusal.log`.

### F8 — reservations are host-local while the estate has two driver hosts · live

`infra/reservations.py` says "the only processes competing for slots are the deploys this host
runs". Since the queue moved to the dashboard CT (2026-12-05) the dev host and `.213` each keep
their own `~/.tezcatlipoca/slot-reservations.json` while both may deploy to the same node, so the
ledger no longer closes the race it exists for. This run and the CT's live `sliver-practice-4box`
range (engine 2700) reserved overlapping vmid spaces in two different files; only the Proxmox read
prevented a collision. Fix: key the ledger on the range (a section in the estate document, already
the ownership authority).

### F9 — the co-tenancy override is not expressible through a submit · live

`scrim/staging.py::check_co_tenancy` refuses an event whenever another tezcatlipoca range runs on
the node, unless `TEZ_ALLOW_COTENANT=1` is in the driver environment. Four ranges were running, so
every event was refused. The only place to set it on the official queue is the CT's
`tez-engine.env`, which disables the guard for **every** session's runs; `dashboard/runner.py`'s
scrim flag whitelist has no `allow_cotenant`. Fix: a per-run param that sets the env for that child
only, and a refusal that names each range with its activity (idle ≠ mid-deploy).

### F10 — the corpus audit, corrected · live

Measured with the engine's own gates on a clean `origin/main` worktree
(`.night/evidence/08-corpus-deployability-on-main.txt`): **20 of 32 deployable**. Twelve blocked:

- **4 by template names with no twin on this node**: `amongus-cde` (`base-centos8-fix`,
  `base-ubuntu20.04-fix`, `base-windows-server-2019`), `example` (`tmpl-ubuntu-22`),
  `pfsense-ad` and `pfsense-rvb` (`base-fedora44-fix`).
- **8 by catalog pin errors**: `badauto-smoke-1box`, `cov-full-a/b/c`, `crimson-relay`,
  `redtest-2box-2026-10`, `scrim-one-light`, `tlaloc-smoke`.

Note the direction of the earlier error: from the stale branch I reported 25/32 blocked and called
it an estate problem. It is mostly a **branch** problem; the estate blocks 4, and pins block 8.

### F11 — the run manifest records no lane/endpoint data · live

`scrim/run_manifest.py::record_phase` persists `competition`, `teams`, `duration_min`, `t0`,
`keep_range`, `keep_templates`, `blue_watchdog`, `pacing` — not `blue_concurrency`, and not which
endpoint/model each team was bound to (`scrim/endpoints.py::blue_ep`). A "blue was slow" verdict
therefore cannot be attributed to the model or the lane after the fact, and the archive review in
`analysis/` reconstructs concurrency from argv scattered through logs. Both belong in the manifest.

### F12 — `attacker-authorized-keys` needs vars nothing supplies · live

Six competitions pin it as a bare name (`scrim-one-light/box_vulns.json:58`, `crimson-relay`,
`cov-full-a/b/c`, `badauto-smoke-1box`); the catalog tool correctly says the plant would fail
without `PUBLIC_KEY`/`USERNAME`, and no engine code supplies them (`grep -rn PUBLIC_KEY` over the
engine: nothing). The corpus contains the opposite remedy too: `snap-trial` dropped the pin, noting
"it needs vars this comp pins nowhere" (defs `d0eff05`). Pick one: ship the vars (the deploy knows
the box user and holds the estate public key), or make the pin illegal by lint and remove it.

### F13 — the blue sandbox contains canonical runs, not manual ones · live (verified)

Verified by running the harness's own `blue_agent.sandbox_argv()` and reading through it. A run
under the canonical data root is contained; a manual run is not:

| path | from a manual-run cycle (workspace under `.night/runs/…`) | why |
|-|-|-|
| `/home/hna/tezcatlipoca-dashboard/.night/…` | masked | `_data_root()` finds the ancestor named `runs` and masks it |
| `/home/hna/.ssh`, `/home/hna/.tezcatlipoca` | masked | explicit masks |
| **`/home/hna/dev/tezcatlipoca/.env`** | **readable** — the estate API token | not on the mask list |
| **`/home/hna/tez-engine.env`** | **readable** — same token, plus box/team secrets | not on the mask list |
| **`/home/hna/tez-dashboard-data/runs`** | **listable** — the canonical data root of every run | can only mask *one* root: the one the run lives under |

The original incident (`run-c5625d98-run11`: a blue cycle read other runs' `proxmox` keys) is
therefore still reachable by any manual run, which is the supported recovery path. Root cause: the
mask set is derived from the run's own location, but the secret-bearing paths are *configured*
(`TEZ_ENGINE_ENV_FILE`, `TEZ_ENGINE_PROXMOX_FILE`, `TEZ_DASHBOARD_DATA`). Fix: mask the resolved
data root **and** the configured data root, the engine env file's directory, and the operator's
checkout parents — a fixed list, not a derived one.

### F14 — the sanctioned queue cannot drive the club gateway as configured · live

The dashboard CT's `/home/hna/tez-engine.env` has `TEZ_SCRIM_API_KEY`, `OPENROUTER_API_KEY`,
`DEEPSEEK_API_KEY` — but **no `TEZ_LITELLM_API_KEY`**, while `scrim/endpoints.py::api_key` requires
exactly that env for `https://litellm.dawgsec.com/v1` and refuses without it. Its
`TEZ_BLUE_BASE_URL=http://10.0.0.143:4000` points at a gateway that is **down** (no listener on
`.143:4000`; `curl` returns nothing). So a dashboard-submitted scrim aimed at `qwen3.8-flash-next`
would fail on a missing key before running a cycle — which is why manual runs keep happening from
this host. Fix: add `TEZ_LITELLM_API_KEY` to the CT env (and point `TEZ_BLUE_BASE_URL` at a live
gateway), or make the runner materialise the key from its own `.env` the way it materialises the
Proxmox key.

## Corrections to claims made earlier in this session

- "25 of 32 competitions cannot deploy" — **wrong**, an artifact of the stale branch. On current
  `main` it is 20 of 32 deployable; the estate blocks 4 by template names and pins block 8.
- "8 lanes requires an 8-team field, and none exists" — the first half holds (lanes = teams:
  `scrim/event_run.py` sizes a semaphore per endpoint+model and `blue_agent.blue_feed_loop` runs one
  cycle per team), but `scale8-scrim-2026-10-01` **is** deployable on main. What blocks 8 lanes is
  RAM (96 GiB steady-state against 91 GiB available), not the competition.
- "the 4-team plan is what fits" — measured now: 4 teams of 12 GiB fit; 6 are marginal; 8 need the
  co-tenant workshop load to go idle.

## State left behind (verified)

- **Estate**: `destroy-competition.py --comp-dir … --yes` exited **0** with "estate clean for this
  ownership set". It destroyed this run's 6 VMs (`quotient-engine` 1900, `engine-template` 2040,
  four goldens 2050-2053) and four bridges. It refused to touch 11 VMs whose tags lacked this run's
  ownership set — including the other live `sliver-practice-4box` range (`run-0efc2f59`), the CT's
  `scrim-one-light` (`run-166a1729`) and the agent-scrim/maccdc ranges — which is the safety rail
  working as designed. No leftovers tagged `run-7fb43371`; 0 slot reservations held.
- **Templates**: a *full* teardown was chosen deliberately (the goldens were built by stale code;
  the next run should build from current `main`).
- **Checkout**: the shared `tezcatlipoca-engine` checkout had `.env` and `proxmox` (estate token +
  SSH key) installed for the manual run — both removed. The stale `vendor/nakon` tree was removed;
  `vendor/nakon` is now a symlink to `/home/hna/nakon` (F2's fix). No commits, no branch changes:
  `fix/scrim-gate-truth` is still `ahead 3` exactly as found.
- **Processes**: scrim driver, its deploy child and the watcher are all stopped.
- **Artifacts**: the eight throwaway workspaces were pruned; the failure logs that evidence the
  findings are preserved with descriptive names in `.night/evidence/`, along with the endpoint probe
  and both corpus audits.

## To continue

The one-line version: **rehearse from current `main` in a fresh worktree, through the dashboard if
its env is fixed, at a field size the node can hold.**

1. **Code under test**: land `fix/scrim-gate-truth` on `main` (squash, per `AGENTS.md`) or drop it
   and rehearse `main` — but do not rehearse a 56-commit-stale branch. The branch's three
   unpushed commits are the sandbox/capture/report work from Dec 2; decide before re-cutting.
2. **Driver**: fix the CT env (`TEZ_LITELLM_API_KEY`, `TEZ_BLUE_BASE_URL`) and use the queue — or,
   if manual, use `tools/scrim-run.py --ref origin/main`, which cuts the worktree and installs the
   four prerequisites correctly.
3. **Field**: `scale8-scrim-2026-10-01` (12 GiB/team, 5 boxes) at **4 teams now**; raise to 6-8
   when the co-tenants idle. Teams = lanes; `--blue-concurrency` equal to the team count is the
   honest value, and 8 slots only mean something with 8 teams.
4. **Before the event**: raise `TEZ_BOX_CLOUD_INIT_TIMEOUT` to ≥1800 on the driver host (F5), and
   expect the first deploy after a code change to rebuild the engine template and goldens.

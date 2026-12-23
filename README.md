# tezcatlipoca-dashboard

The central place range runs happen: one service that queues and executes
deploy/verify/destroy/scrim runs against tezcatlipoca engine worktrees, pushes stage
completion to waiting agents over MCP and to humans over the web UI, and keeps every
run's state and evidence in its own data dir.

- **Engine** (execution): github.com/DawgSecTeam/tezcatlipoca — drivers run against a
  per-run workspace copy via `--comp-dir`.
- **Competition definitions**: github.com/DawgSecTeam/tezcatlipoca-competitions —
  read-only here; every run seeds a workspace snapshot.
- **Estate ground truth** (hosts, endpoints, node names, datastores, token sources, live
  ownership): the engine repo's gitignored `../tezcatlipoca/infrastructure-status.md` —
  read it before a deploy; do not copy its values into this repo.

## Run model

A run pins a tezcatlipoca git ref (branch/SHA/tag) and a competition. The runner:

1. cuts an engine worktree at the ref under `<data>/runs/<id>/engine` — the ref defaults to
   `config.DEFAULT_ENGINE_REF` (the pinned estate release tag; `TEZ_ENGINE_REF` overrides it, e.g. a SHA pinned for an event), and provisioning
   fetches `origin` first so a branch name means the fresh one, not whatever the clone had at
   clone time,
2. seeds the comp's definitions into `<data>/runs/<id>/comp` (per-run state stays in
   the workspace; the competitions repo stays definitions-only),
3. drops the engine configuration into that worktree: `TEZ_ENGINE_ENV_FILE` as `.env` and,
   when set, `TEZ_ENGINE_CONFIG_FILE` as `tezcatlipoca.toml`. A worktree is a fresh checkout
   and both files are gitignored, so without one of them a driver starts with no endpoint,
   node or API token,
4. runs the driver (`create-competition.py` / `verify-competition.py` /
   `destroy-competition.py` / `run-agent-scrim.py` / `redeploy-competition.py`) with
   `--comp-dir <workspace>`,
5. emits one stage event per step — a deploy's `[N/8]` phases from the estate document's
   `run.last_phase` (through `dashboard/estate.py`, the service-side mirror of the engine's
   `estate.state.load_flat`), a scrim's phases from its own
   `.automated-tests/<run>/run.json`, and a single stage for the actions whose driver
   reports none (`verify`, `destroy` → `teardown`, `redeploy`); every event carries
   `index`/`total`,
6. archives evidence and removes the worktree.

### Where a range's state lives

A range's state is the competition's monolithic **`estate-state.json`**: `identity` /
`secrets` / `roster` / `templates` / `run` sections plus a `resources` list (every VM and
bridge the deploy created — engine, team boxes, goldens, the engine template, jumps,
bridges). Nothing in the dashboard writes it; the engine does, and every reader here agrees
with `estate.state.load_flat` on its shape:

| Reading | Source |
|---|---|
| deploy progress / run id | document `run.last_phase`, `identity.run_id` |
| range liveness | document `resources` (a destroy forgets each VM as it goes) |
| engine IP | `identity.engine_mgmt_ip` (the read behind `estate.engine_setup.engine_ctx`) |
| teams/boxes/networks/machines | document `resources` + `teams.json` |
| teardown steps | the document's `teardown` section |

Because the document carries **every generated password, the run id and the VM inventory**,
workspace seeding treats it as runtime state and strips it on a fresh seed (keeping it only
when resuming a workspace that already exists, i.e. the same range). Seeding one in from the
definitions repo would make a fresh deploy adopt a previous run's identity.

Engine settings resolve from `.env` (canonical `TEZ_*` names) or from a `tezcatlipoca.toml`
profile. `TEZ_PAUSE_FILE`, `TEZ_OPS_URL`/`TEZ_OPS_TOKEN`, `TEZ_COMPETITIONS_ROOT` and
`TEZ_DASHBOARD_*` are read from the environment.

Concurrency is parallel: several runs — including several of the same competition — may
execute at once, each in its own worktree and workspace. The engine's preflight/locks stay
the collision authority: a submit whose parameters provably collide (vmids, engine IPs)
fails fast at the engine with that refusal.

## Ranges

A range is a WORKSPACE, not a competition: two concurrent deploys of one competition are two
ranges, and grouping them by `comp_id` would let one teardown retire the other. Every
verify/destroy/redeploy run records the workspace it acted on (`params._destroy_comp_dir`),
while a deploy/scrim run's own workspace is `<run dir>/comp`, so the service groups any run to
its range without asking the estate.

`GET /api/ranges` reads each range's state from the workspace itself rather than from the run
records: `building` (a run is queued or running), `live` (the estate document still records a
VM — the document's `resources` list is the inventory its teardown drains, and the run that
built the range having failed means nothing), `retired` (those resources are gone and a
destroy ended rc=0), or `teardown_failed` (they are gone, the newest destroy ended non-zero —
the estate never owned red01, so a VM holding the LLM key can outlive its range; the
document's `teardown` section records which teardown steps actually completed). Only `building`, `live` and `teardown_failed` reach the board. Retirement is
enforced on the way in too: `submit` refuses verify/destroy/redeploy against a retired range,
naming the run that retired it, which is what stops a dead range from collecting teardown
attempts forever.

Two ranges of one competition on ONE node each need their own team vmid block and their own
engine management address, because the engine env the runner shares across runs pins both as
single values (`TEZ_TEAM_IDENTIFIERS`, `TEZ_ENGINE_MGMT_IP`) and the node catalog holds one
`engine_mgmt_ip` per node. `team_identifiers` ("130,131") and `engine_mgmt_ip` are
therefore per-run submit inputs, passed through to `create-competition.py`'s
`--team-identifiers`/`--engine-mgmt-ip`; absent, a run keeps the env/catalog defaults exactly
as before.

A `--teams-only` teardown retires a range but keeps this competition's engine template and
goldens for its next run. The board carries them as `kept_templates` /
`reclaimable_templates`, and a full destroy is allowed to resolve that retired workspace
(only while it has no live VMs); all other actions still refuse it.

### Retention

Two sanctioned operations, neither of which ever deletes a workspace.

`python3 -m dashboard.retention <run-id>` reclaims ONE run dir: it refuses unless that run's
range is already retired (the same gate `POST /api/ranges/retire` records), then MOVES
`<data>/runs/<run-id>` to `<data>/retired-runs/<YYYY-MM-DD>/<run-id>` — `comp/` and its
evidence tree included. A non-retired range whose workspace is gone is reported as
`workspace_missing` by `GET /api/ranges` and the inventory, so the board cannot silently
lose it.

`python3 -m dashboard.retention --relocate [--archive DIR] [--apply]` reclaims a whole data
dir: it MOVES every run dir whose range is **not** live/building into
`DIR/<run-creation-date>/<run-id>/` (default `~/tez-run-archive`), then rewrites the paths the
service stores — `run_dir`, `log_path`, `params.comp_dir`/`_destroy_comp_dir`,
`range_retires.range_key`, `range_tokens.range_key` — so the board, run logs, artifacts and
diagnosis keep resolving. It refuses while any run is in flight, writes `MANIFEST.json`, is
idempotent, and dry-runs unless `--apply`. The 2026-12-01 archive (246 run dirs, 27 GB) was
this operation; the live range's workspace stayed put.

## Logging

Every service logger lives under `dashboard.*` and writes one timestamped line to stderr
(the journal under systemd); `TEZ_DASHBOARD_LOG_LEVEL` sets the level and
`TEZ_DASHBOARD_LOG_FILE` adds a rotating 5 MiB × 3 file. A run's own `run.log` is the
operator's first surface: the runner appends a `[dashboard] <state> rc=… [: reason]` line
when it finishes, crashes, or is closed as an orphan after a restart, and the terminal
lifecycle event carries the same `error`. The log holds the driver's deploy banner, so it is
created 0600 (with the run dir 0700 and `dashboard.sqlite3` 0600); the engine console is asked
for redacted output (`TEZ_REDACT_CONSOLE=1`) and the runner scrubs any estate secret that still
reaches the log — team passwords included — on every finish path and on orphan
reconciliation. Background scoring polls and MCP event pumps log
a traceback instead of swallowing it. `TEZ_DASHBOARD_SHUTDOWN_GRACE` (default 10s) bounds
the graceful stop so an open SSE stream cannot make systemd time out and abort the process.

## Auth, transport and node health

`TEZ_DASHBOARD_TOKENS` is required: comma-separated `client-name=token` pairs, both `/api`
and `/mcp` require one, and `/api/health` stays open. The service **refuses to start** with an
empty set or a malformed pair (an empty set used to mean "no auth"); for a local dev instance
set `TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED=1`, never on a shared network. Every successful auth
is logged with its client name, and each run records the authenticated client as
`params.submitted_by`; a submitted `engine_ref` must be branch/tag/SHA-shaped (letters, digits,
`.`, `_`, `/`, `-`; no leading `-`, no `..`, no shell metacharacters) or the API answers 400.

The listener is plain HTTP unless **both** `TEZ_DASHBOARD_TLS_CERT` and `TEZ_DASHBOARD_TLS_KEY`
are set (uvicorn then terminates TLS; the student-portal listener shares the same termination,
so point the Tunnel origin at `https://` in that case). Without them the service logs a
startup warning: bearer tokens and run logs are not encrypted on the wire.

A background probe checks every Proxmox node's API endpoint every 30s and records
`last_ok`/`last_error` per node; `GET /api/health` carries the recorded map under `nodes`, and
`GET /api/nodes` carries it under `health` (`?refresh=1` probes now). `PUT /api/nodes` refuses
an endpoint change that would silently move a stored token to a new host: supply the new
host's token, or pass `confirm_token_reuse: true` to keep the stored one deliberately.

## API (bearer token, `Authorization: Bearer <token>`)

| Route | What |
|---|---|
| `GET /api/health` | liveness, service identity, recorded node health |
| `GET /api/comps`, `GET /api/comps/{id}` | competition summaries / detail (from the comps repo) |
| `PUT /api/comps/{id}/compfile`, `/boxes[...]`, `/injects[...]`, `/packet` | competition editing (same contract as the old webui) |
| `GET /api/nodes`, `PUT /api/nodes` | the node catalog (masked — tokens are write-only) + recorded node health |
| `POST /api/runs` | submit `{comp_id, action, engine_ref?, teams?, scoring_vmid?, team_identifiers?, engine_mgmt_ip?, nodes?, engine_node?, team_node?, params?}` |
| `POST /api/ranges/retire` | retire a range reclaimed outside the queue (`{range\|run, by, force?}`); refused while it still records live VMs unless `force` is set |
| `GET /api/runs`, `GET /api/runs/{id}` | run records (`state`, `stage`, timings, rc) |
| `GET\|PUT /api/ranges/{id}/student-portal` | publication state and toggle for the range |
| `GET /api/ranges` | ranges derived from run workspaces (state, retire, runs) |
| `POST /api/runs/{id}/cancel` | kill the run's process group |
| `POST /api/runs/{id}/pause` | hold a deploy at its next phase boundary (`{run, detail}`) |
| `POST /api/runs/{id}/resume` | withdraw the request, or let a held deploy continue |
| `GET /api/competition?range=<key>` | one range's competition lifecycle (state, rounds, admin links + logins) |
| `GET /api/requests` | reset requests the deployed portals pushed |
| `POST /api/requests/{id}/approve` | submit a redeploy-reset run for the requested box (the run's exit resolves the request) |
| `POST /api/requests/{id}/deny` | refuse the request |
| `POST /api/ops/requests` | the portals' sync endpoint — per-range ops token, NOT the bearer token |
| `GET /api/runs/{id}/log?since=N` | log tail by byte offset |
| `GET /api/runs/{id}/events?since=N` | event cursor recovery (no polling loops needed) |
| `GET /api/runs/{id}/events/stream` | SSE of live run events |
| `GET /api/runs/{id}/artifacts` | collected evidence tree |
| `GET /api/runs/{id}/artifacts/file?path=` | one artifact file (paths under the run's evidence tree only; secret shapes — `.env`, `.jar`, keys, credlists — are refused) |
| `GET /api/runs/{id}/inventory` | the range's deployed infrastructure, projected from its workspace |
| `GET /api/runs/{id}/diagnosis`, `GET /api/ranges/{id}/diagnosis` | deterministic triage: headline, quoted cause, next step (see **Diagnosis**) |

## Web UI

The React app has four surfaces: **Active ranges** (`/` — one card per range that is building
or up, plus a one-line tombstone per recently retired range; dead attempts never board and stay
on **Runs**, `/runs` — every run with a detail drawer), a per-run management page at
**`/c/{id}/runs/{run}`** (Overview: sourced facts, the stage display, timeline and this run's
own output; Teams: the range's teams, boxes and redeploy actions; Infrastructure: the deployed
networks, boxes and machines from the inventory; Evidence: collected files grouped by the run
that produced them; `/scrims/{id}` redirects here), and the per-competition editor under
`/c/{id}`.

## Public student portal

Set `TEZ_STUDENT_PORTAL_PORT=8660` on the dashboard container. The student listener accepts
requests for any hostname; `TEZ_STUDENT_PORTAL_HOST` is optional and only supplies a preferred
link in the operator UI. Configure a Cloudflare Tunnel public hostname with the HTTP origin
`http://127.0.0.1:8660` when the connector shares the dashboard's network namespace.
For a connector on another host, set `TEZ_STUDENT_PORTAL_BIND` to the dashboard's private
address or `0.0.0.0` and use the dashboard's reachable address as the Tunnel origin.
Keep the dashboard listener on its private network. The published hostname must preserve
its Host header and allow HTTPS and WebSocket traffic.
For a locally managed connector, use the [example ingress](deploy/student-tunnel.example.yml).
[Cloudflare Tunnel routing](https://developers.cloudflare.com/tunnel/concepts/routing/)

Deploy with `portal 1` and an engine ref that supports the student origin. Set the private
`TEZ_PUBLIC_URL` to the dashboard address range engines can reach for reset sync. In a deployed
range's **Overview**, turn on **Public student portal**. Publish a single range per competition.
The dashboard checks the origin's run identity over SSH before enabling it. It uses the engine
driver's recorded SSH key and known-hosts file. Unpublishing ends public console sessions and
removes the event from the chooser.

Before public rollout, rotate any credentials disclosed during planning. Stage two published
competitions with the same team numbers and verify their logins, packets, resets and WebSocket
consoles over the HTTPS Tunnel hostname. Unpublish one while its console is open and check that
it disconnects. Confirm the public hostname has no dashboard API, MCP, or white-team routes.

## Deploy, then start

A deploy no longer starts the competition: it ends with everything built, teams seeded and
the student portal up — but the engine paused and the competition clock unstarted. The run
page of the deploy gains a **Competition** panel once it finishes: Start, Pause scoring,
Resume, End (End captures the final scoreboard into the range's evidence dir and freezes
scoring — terminal), plus links into the Quotient admin pages (scoreboard, /admin,
/announcements, /injects) with the logins that work there. Under the hood each action is a
run of the engine's `competition-ops.py` in the range's workspace. The range page's command
bar and the panel are withheld while the range is busy (a deploy building it, or a
verify/reset/teardown in flight): the engine answers `/api/engine` before the later build
phases finish, so an engine poll alone is not readiness. A Start submitted in that window is
refused by the queue rather than racing the build. The old one-shot behavior ("start the
competition right after deploying") is a checkbox in the deploy
panel. Team
removal is a **Delete team** button on the run page's Teams tab: it runs
`destroy-competition.py --team <key>` — this team's clones die, the rest of the range is
never addressed, and the team is deactivated (Quotient has no hard delete) with its
scoreboard + portal logins revoked.

### Reset requests

A deployed portal can file box-reset requests to the dashboard: a team hits "Request reset"
on its portal box card, the request lands in the dashboard's bell (top right) and on the
range's Teams tab, and Approve submits the reset. The channel exists when the service env
sets `TEZ_PUBLIC_URL` (the portal reaches the dashboard there) and the deploy was submitted
through the dashboard — the per-range ops token is minted at submit and the portal's sync
converges on the dashboard's statuses (approved / denied / done / failed).

### Pausing a deploy

`Pause after next stage` on a run page asks the driver to hold at its next phase boundary: the
phase in progress finishes and the process parks there — the only consistent place to stop, since
a phase can have a Proxmox API burst or a VM build in flight. The range stays `building`, the
deploy lock stays held, and `Resume` carries on in the same process. Only `deploy` has
boundaries (verify/destroy/redeploy report one stage; a parked scrim would freeze its harness
while red, blue and the clock keep running), a request is refused when the run's engine ref
predates the hook, and a held run shows the phase it stopped after. The engine side is
`deploy_lib/pause.py` in the tezcatlipoca checkout.

## Diagnosis

`GET /api/runs/{id}/diagnosis` and `GET /api/ranges/{id}/diagnosis` answer "what's wrong"
from local facts only: the run record (state, stage, rc, error), its stage events, the last
200 KB of its log re-aligned to whole lines, and the range workspace's estate document. No
engine is polled and no model is consulted, so the answer is instant and reproducible. The
run page shows the card above General whenever there is something to report, quoting the
failing line with a jump into the log; the range overview swaps its "Attention needed"
heuristic for the same verdict, and the newest run's cause rides up into it.

The rules are signatures an operator would recognise — a missing driver dependency,
`opencode` absent from PATH, an engine ref that does not resolve, SSH/Proxmox auth, a
preflight collision, an unreachable host, a full disk, a killed process — plus run states
(orphaned by a restart, held at a phase boundary, silent for too long, queued too long) and
range facts (teardown incomplete, workspace missing, kept templates, degradations, pending
requests, an unreachable engine). A failed run quotes exactly one log line, with
token/password/URL-userinfo values redacted, and the estate document is never serialized —
the same reason `run_view` withholds raw `error` from the board.

`TEZ_DIAGNOSE_STALL_SECONDS` (default 600) sets the silence threshold for the "running but
stalled" warning; `TEZ_DIAGNOSE_TAIL_BYTES` (default 200000) bounds the log read.

## MCP (`/mcp`, Streamable HTTP, same bearer token)

Tools: `list_comps`, `get_comp`, `submit_run`, `list_runs`, `get_run`, `watch_run`,
`unwatch_run`, `cancel_run`, `pause_run`, `resume_run`, `get_run_log`, `get_run_events`,
`get_artifacts`, `diagnose_run`, `diagnose_range`.

`diagnose_run`/`diagnose_range` return the same JSON the HTTP routes do. An agent asking
"why did this fail?" should reach for them first: they collapse the
`list_runs` → `get_run` → `get_run_log` → `get_run_events` → `get_artifacts` chain into one
local call and hand back the cause, the quoted line and the next step.

## Nodes

Which Proxmox hosts a run may deploy to is a per-run input, not the service env. The
dashboard holds a node **catalog** in `<data>/nodes.json` (0600, edited in the UI or via
`PUT /api/nodes`); a run selects from it (`nodes: ["<node-name>"]`) and the runner writes that
subset to the run dir as the engine's node list, passed with `--nodes`. Tokens live only
in the catalog and ride the run's process env under a derived `token_env` name, so no
secret reaches a worktree, a run record, or the API (the catalog view carries
`has_token` only). A run with no nodes selected keeps the old behavior: single-node from
whatever `TEZ_ENGINE_ENV_FILE` points at. Every catalog token is injected into every run's
env, so a later verify/destroy resolves its placement's `token_env` without re-sending the
list.

`watch_run(run_id)` subscribes the MCP session: stage/lifecycle events are then **pushed**
as `notifications/message` on the session's stream (structured `data`:
`{type: "run_event", run_id, kind, stage, ...}`) until `unwatch_run` or the session ends.
It replays the event cursor from `since` on subscribe, and for a run that is already terminal
it returns the terminal event and says the stream is closed instead of promising a push that
cannot come; `get_run_events(run_id, since)` recovers missed events after a reconnect — the
cursor is the event sequence number — and reports the same `closed` flag. An SSE client
(`GET /api/runs/{id}/events/stream?since=`) gets the same replay and the stream ends when the
run does.

Two facts a pusher must respect: every event a run records is published to the event bus by
`RunManager._emit` (recording without publishing left `watch_run` and the SSE stream silent),
and the push only lands on a **handshake-era** session. Protocol revision 2026-07-28 makes
`notifications/message` a per-request opt-in that rides that request's own stream, so a
connection-scoped emitter delivers nothing; an `mcp` `ClientSession` negotiates 2025-11-25 and
receives pushes, while a session that adopts 2026-07-28 does not (`watch_run` says so instead
of promising them, and the cursor is the fallback).

## Run-host prerequisites

The service's interpreter runs the engine drivers AND the red agent, and the drivers shell out to
host tools — so the host needs more than the Python deps:

| Need | Why | Notes |
|---|---|---|
| `requirements.txt` in the service venv | the drivers import the engine deps (toml, requests, urllib3, yaml, dotenv, Pillow, cryptography, websocket-client), `paramiko` for bad-auto, `mysql-connector-python` for nakon's catalog | `submit_run` refuses up front when one is missing |
| `opencode` | every blue cycle is an `opencode run`; absent → all cycles rc=127, run looks undefended | `~/.opencode/bin` is prepended to the driver PATH (`TEZ_OPENCODE_BIN` overrides) |
| `sshpass` | Windows boxes are reached over password auth | user-space `~/.local/bin` is on the driver PATH (no sudo needed on Fedora) |
| `ssh`, `scp`, `curl`, `git`, `jq` | driver plumbing | distro packages |

Health check before submitting: `python3 -c "import toml, paramiko, mysql.connector"` in the
service venv, `command -v opencode sshpass`, and `GET /api/health`.

## Running locally

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in tokens, repo paths, engine settings
.venv/bin/python service.py
```

`web/` is the React frontend (`cd web && npm install && npm run build`); the service
serves `web/dist`. Deployment on the ops host is a systemd unit — see `deploy/`.

### Testing

The suite must run under the service interpreter: `RunManager.submit` refuses when that
interpreter cannot import the engine driver deps, so a bare `python3 -m pytest tests` fails
21 lifecycle tests with that refusal rather than the real cause (`tests/conftest.py` now
stops the run with one message instead). Engine suites are green under the same interpreter.

```bash
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest tests -q                 # dashboard
cd ../tezcatlipoca && python3 -m pytest tests -q    # engine, if working there
```

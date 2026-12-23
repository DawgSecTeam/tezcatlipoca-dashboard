# tezcatlipoca-dashboard

Central run queue and web UI for [tezcatlipoca](https://github.com/DawgSecTeam/tezcatlipoca) range operations. Queues and executes deploy/verify/destroy/scrim runs against engine worktrees, pushes stage events to agents over MCP and to humans over the web UI, and keeps each run's state and evidence in its own data dir.

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in tokens, repo paths, engine settings
.venv/bin/python service.py
```

The React frontend lives in `web/` (`cd web && npm install && npm run build`); the service serves `web/dist`. See `deploy/` for the systemd unit.

## Concepts

- **Run** — one execution of an engine driver (`create-competition.py`, `verify-competition.py`, `destroy-competition.py`, `run-agent-scrim.py`, `redeploy-competition.py`) pinned to a git ref and a competition. Each run gets its own worktree under `<data>/runs/<id>/` and streams stage events.
- **Range** — a deployed workspace. Two concurrent deploys of one competition are two ranges. States: `building`, `live`, `retired`, `teardown_failed`.
- **Competition** — definitions from the [tezcatlipoca-competitions](https://github.com/DawgSecTeam/tezcatlipoca-competitions) repo (read-only here).

## Configuration

All configuration is via environment variables — see [`.env.example`](.env.example) for the full list. Required:

- `TEZ_DASHBOARD_TOKENS` — comma-separated `client-name=token` pairs. Both `/api` and `/mcp` require a bearer token; `/api/health` stays open. The service refuses to start with this empty.
- `TEZ_DASHBOARD_DATA` — where run state, worktrees, logs and evidence live.
- `TEZ_ENGINE_REPO_URL` / `TEZ_COMPETITIONS_REPO_URL` — engine and definitions repos.

## API

All routes require `Authorization: Bearer <token>` except `/api/health`.

| Route | What |
|---|---|
| `GET /api/health` | liveness, node health |
| `GET /api/comps`, `GET /api/comps/{id}` | competition summaries / detail |
| `GET /api/nodes`, `PUT /api/nodes` | Proxmox node catalog |
| `POST /api/runs` | submit a run `{comp_id, action, engine_ref?, ...}` |
| `GET /api/runs`, `GET /api/runs/{id}` | run records |
| `POST /api/runs/{id}/cancel` | kill a run |
| `POST /api/runs/{id}/pause` / `resume` | hold/release a deploy at a phase boundary |
| `GET /api/ranges` | ranges derived from run workspaces |
| `POST /api/ranges/retire` | retire a range |
| `GET /api/runs/{id}/log?since=N` | log tail by byte offset |
| `GET /api/runs/{id}/events?since=N` | event cursor recovery |
| `GET /api/runs/{id}/events/stream` | SSE of live run events |
| `GET /api/runs/{id}/artifacts` | collected evidence tree |
| `GET /api/runs/{id}/diagnosis` | deterministic triage: headline, cause, next step |
| `GET /api/ranges/{id}/diagnosis` | range-level triage |

MCP is exposed at `/mcp` (Streamable HTTP, same bearer token) with tools for listing comps, submitting/watching runs, fetching logs/events/artifacts, and diagnosis.

## Web UI

- `/` — active ranges board
- `/runs` — every run with detail drawer
- `/c/{id}/runs/{run}` — per-run management (overview, teams, infrastructure, evidence, competition controls)
- `/c/{id}` — per-competition editor

## Student portal

Set `TEZ_STUDENT_PORTAL_PORT=8660` to enable the public student portal listener. Configure a Cloudflare Tunnel with the HTTP origin pointing at the dashboard. See `deploy/student-tunnel.example.yml`. Publish a single range per competition from the run page's Overview.

## Testing

```bash
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest tests -q
```

Tests must run under the service interpreter (the venv with `requirements.txt` installed) — the runner refuses to submit when the interpreter can't import engine driver deps.

## Host prerequisites

The service interpreter runs engine drivers that shell out to host tools:

- Python deps from `requirements.txt` (includes engine driver deps: `toml`, `paramiko`, `mysql-connector-python`, etc.)
- `opencode` (blue cycles), `sshpass` (Windows boxes), `ssh`, `scp`, `curl`, `git`, `jq`

Health check: `python3 -c "import toml, paramiko, mysql.connector"` in the service venv, `command -v opencode sshpass`, and `GET /api/health`.

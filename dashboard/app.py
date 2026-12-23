"""Root FastAPI app: comp CRUD, the run queue API (+SSE), MCP at /mcp, web frontend."""

import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.streamable_http import TransportSecuritySettings
from pydantic import BaseModel, ValidationError

from dashboard import auth, comps_api, config, diagnose, estate, evidence, nodes
from dashboard.competition import status_for_range
from dashboard.events import EventBus, snapshot as events_snapshot, stream as stream_events
from dashboard.inventory import build_inventory
from dashboard.logging_setup import configure as configure_logging
from dashboard.mcp_server import build_mcp
from dashboard.ranges import (build_range_board, build_ranges, has_vms, origin_run,
                              range_detail)
from dashboard.runner import RunManager, RunRefused, artifacts_root
from dashboard.store import Store
from dashboard.student_portal import register as register_student_portal

logger = logging.getLogger(__name__)

# A run pins a tezcatlipoca branch, tag or SHA. Restrictive on purpose: the ref reaches git
# through the runner (and a leading `-` would parse as an option), so no shell metacharacters.
_ENGINE_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$")


def checked_engine_ref(ref: str) -> str:
    """Refuse anything that is not branch/tag/SHA-shaped; empty means the service default."""
    if not ref:
        return ref
    if (not _ENGINE_REF_RE.match(ref) or ".." in ref or "//" in ref
            or ref.endswith(("/", ".")) or ref.endswith(".lock") or "@{" in ref):
        raise HTTPException(400, "engine_ref must be a branch, tag or SHA: letters, digits, "
                                 "'.', '_', '/' and '-', not starting with '-'")
    return ref


def count_actions():
    """Actions whose `teams` is a COUNT; everywhere else it is a range selector."""
    from dashboard.runner import RESUME_ACTIONS
    return ("deploy", "plan", "scrim") + RESUME_ACTIONS


class RunBody(BaseModel):
    comp_id: str
    action: str
    # Empty means "the service's pinned engine ref" (config.default_engine_ref) — the API
    # carries a default, not a hardcoded branch, so a run's revision is one service setting.
    engine_ref: str = ""
    teams: int = 2
    scoring_vmid: Optional[int] = None
    team_identifiers: Optional[str] = None
    engine_mgmt_ip: Optional[str] = None
    engine_node: str = ""
    team_node: str = ""
    nodes: list[str] = []
    # The deploy backend for a new range (proxmox|gcp); empty keeps the historical proxmox
    # default. A follow-up action derives it from the range's own state instead.
    platform: str = ""
    # Names the workspace a range action must act on. Optional: without it the manager
    # resolves the competition own range workspace.
    comp_dir: str = ""
    params: dict = {}


def create_app():
    configure_logging()
    # Fail closed (F-066): an empty or malformed TEZ_DASHBOARD_TOKENS is a startup error, not
    # an implicitly public API. `tokens()` raises on a malformed pair; the dev flag is the
    # only way to serve without credentials.
    tokens = config.tokens()
    if not tokens and not config.allow_unauthenticated():
        raise RuntimeError(
            "TEZ_DASHBOARD_TOKENS is empty — refusing to serve the API unauthenticated. "
            "Set comma-separated client-name=token pairs, or "
            "TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED=1 for a local dev instance.")
    if not tokens:
        logger.warning("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED=1: every /api and /mcp request "
                       "is served without a token — local dev only")
    store = Store(config.data_dir() / "dashboard.sqlite3")
    bus = EventBus()
    manager = RunManager(store, bus)
    mcp = build_mcp(manager)
    # Bearer auth is the access guard; the SDK's DNS-rebinding Host check would
    # refuse the LAN clients (421 on any Host but localhost).
    mcp_app = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

    async def probe_nodes():
        # F-072: a recorded last-ok/last-error per node, so a dead estate is visible instead
        # of being inferred from a stale catalog. A probe must never take the service down.
        while True:
            try:
                await asyncio.to_thread(nodes.health, None, True)
            except Exception:
                logger.exception("node health probe failed")
            await asyncio.sleep(nodes.HEALTH_TTL)

    @asynccontextmanager
    async def lifespan(_app):
        # Startup, not construction: a non-terminal row that outlived the service lifetime
        # executing it holds no Popen here, so it can never start, finish or be cancelled
        # (cancel refuses a run this lifetime never spawned) and its range boards as
        # `building` forever — run-31072cb0, stuck six hours on 2026-10-15.
        orphans = manager.reconcile_orphans()
        # An orphaned redeploy or a crash between approving a reset and linking its run left
        # requests `approved` with no writer; reconcile_orphans closes the run, this closes
        # the request (and an approved request with no run was never submitted).
        stranded = manager.reconcile_requests()
        logger.info("dashboard started: data=%s engine_ref=%s tokens=%d orphans_closed=%d "
                    "requests_resolved=%d",
                    config.data_dir(), config.default_engine_ref(), len(tokens),
                    len(orphans), len(stranded))
        probe = asyncio.create_task(probe_nodes())
        try:
            async with mcp.session_manager.run():
                yield
        finally:
            probe.cancel()
            _app.state.close_student_tunnels()
            logger.info("dashboard stopping")

    # F-61: the default /docs, /redoc and /openapi.json routes served the full private API
    # schema anonymously (BearerAuth only guards /api and /mcp). Disabled here and in
    # comps_api (whose routes — docs included — are extended into this router below); the
    # SPA fallback also 404s these paths so a probe sees a clean 404, not a soft-200 index.
    app = FastAPI(title="tezcatlipoca-dashboard", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(auth.BearerAuth)
    register_student_portal(app, store)
    app.router.routes.extend(comps_api.app.router.routes)

    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception):
        # uvicorn only writes a traceback for exceptions that escape the app; logging it
        # here keeps a 500 attributable to the route and the run/journal it came from.
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "internal server error"}, status_code=500)

    @app.get("/api/health")
    def health():
        # Report the checkouts a fresh install lacks: /api/comps 503s without the competitions
        # clone and no run can start without the engine clone, so "ok: true" alone let a broken
        # install look healthy (2026-11-06 audit).
        missing = [str(p) for p in (config.competitions_checkout(), config.engine_checkout())
                   if not p.is_dir()]
        body = {"ok": not missing, "service": "tezcatlipoca-dashboard",
                # Recorded by the background probe; a health read never dials the estate.
                "nodes": nodes.health()}
        if missing:
            body["missing"] = missing
            body["hint"] = ("clone these checkouts (or submit one run — the runner clones both "
                            "on first use)")
        return body

    @app.post("/api/runs")
    def submit(body: RunBody, request: Request):
        engine_ref = checked_engine_ref(body.engine_ref)
        params = dict(body.params or {})
        # Attribution (F-067): the run record names the authenticated client that submitted
        # it; an over-the-wire caller cannot set this field itself.
        params["submitted_by"] = getattr(request.state, "client_name", "") or "unauthenticated"
        # The body's convenience fields are DEFAULTS: `params` already carries the driver's
        # own flags (a redeploy's teams selector, boxes, mode), and body.teams' 2 would
        # otherwise clobber an explicit params["teams"].
        # `teams` is a COUNT only for the actions that deploy; on a redeploy/verify/start it
        # is a SELECTOR (or meaningless), so the body's default of 2 became `--teams 2` and
        # refused a one-team range (live: snap-trial, 2026-11-13).
        defaults = [("scoring_vmid", body.scoring_vmid),
                    ("team_identifiers", body.team_identifiers),
                    ("engine_mgmt_ip", body.engine_mgmt_ip),
                    ("engine_node", body.engine_node), ("team_node", body.team_node),
                    ("nodes", body.nodes)]
        if body.action in count_actions():
            defaults.insert(0, ("teams", body.teams))
        for key, val in defaults:
            params.setdefault(key, val)
        if body.platform:
            params.setdefault("platform", body.platform)
        # Only `params` reaches the runner, so a top-level comp_dir used to be dropped
        # silently and the action fell through to range auto-resolution — which then targeted
        # whatever workspace looked newest (live 2026-10-15: a refused run stub shadowed the
        # live range and the action died on "no engine management IP recorded"). Honour the
        # documented body field as the same default the other convenience fields are.
        if getattr(body, "comp_dir", ""):
            params.setdefault("comp_dir", body.comp_dir)
        try:
            return manager.submit(body.comp_id, body.action, engine_ref, params)
        except RunRefused as e:
            logger.warning("refused %s %s: %s", body.comp_id, body.action, e)
            raise HTTPException(409, str(e))

    @app.get("/api/ranges")
    def ranges_list():
        return build_ranges(store)

    # Static route first: "board" must never be interpreted as an opaque range id.
    @app.get("/api/ranges/board")
    def ranges_board():
        return build_range_board(store)

    class RetireBody(BaseModel):
        # The reclaim knows the workspace, or only the run id it reclaimed by
        # (`destroy-competition.py --orphan-run` takes the estate document's run id).
        range: str = ""
        run: str = ""
        by: str = "orphan reclaim"
        # A forced retire is the operator asserting the reclaim already destroyed the VMs even
        # though the workspace still records them; it is logged and surfaces as
        # `retired_but_live` on the board rather than silently reading like a clean retire.
        force: bool = False

    @app.post("/api/ranges/retire")
    def retire_range(body: RetireBody, request: Request):
        """Retire a range reclaimed OUTSIDE the queue (`destroy-competition.py --orphan-*`).

        The reclaim destroys the VMs by tag and deletes the workspace, so no `destroy` run ever
        reaches the store and the stale document kept reading `live` (and kept resolving bare
        range actions to a dead workspace).
        """
        claimed = str(Path(body.range).resolve()) if body.range else ""

        def matches(rng):
            if claimed and rng["key"] == claimed:
                return True
            return bool(body.run) and (body.run in {run["id"] for run in rng["runs"]}
                                       or body.run == estate.load_flat(rng["key"]).get("run_id"))

        found = [rng for rng in build_ranges(store) if matches(rng)]
        if not found:
            raise HTTPException(404, f"no such range: {body.range or body.run}")
        if len(found) > 1:
            raise HTTPException(409, "the run id names several ranges: "
                                     + ", ".join(rng["key"] for rng in found))
        rng = found[0]
        # Liveness proof (F-071): a retire hides the range from the board and makes every
        # control refuse it, so it must not be possible to retire a range whose estate
        # document still records infrastructure without saying so explicitly. Re-retiring an
        # already-retired range is harmless; the hiding already happened.
        still_live = rng["live"] or has_vms(rng["key"])
        if still_live and not body.force and not store.get_range_retire(rng["key"]):
            raise HTTPException(
                409, f"range {rng['id']} still records live infrastructure "
                     f"({rng['key']}); reclaim it first, or pass force=true to retire it anyway")
        if still_live and not store.get_range_retire(rng["key"]):
            client = getattr(request.state, "client_name", "") or "?"
            logger.warning("retiring %s on an explicit force request from %r (%s): its estate "
                           "document still records VMs", rng["key"], client, body.by)
        store.retire_range(rng["key"], rng["comp_id"], body.by)
        return next(r for r in build_ranges(store) if r["key"] == rng["key"])

    @app.get("/api/ranges/{range_id}")
    def get_range(range_id: str):
        rng = next((rng for rng in build_ranges(store) if rng["id"] == range_id), None)
        if rng is None:
            raise HTTPException(404, f"no such range: {range_id}")
        return range_detail(store, rng)

    # A range's answer composes its own state with its runs' diagnoses, so the board's
    # "Needs attention" chip can lead somewhere that names the cause and the next step.
    @app.get("/api/ranges/{range_id}/diagnosis")
    def range_diagnosis(range_id: str):
        rng = next((rng for rng in build_ranges(store) if rng["id"] == range_id), None)
        if rng is None:
            raise HTTPException(404, f"no such range: {range_id}")
        return diagnose.diagnose_range(store, rng)

    @app.get("/api/runs")
    def runs(state: str = "", comp_id: str = ""):
        return store.list_runs(state=state or None, comp_id=comp_id or None)

    def _run_or_404(run_id: str):
        run = store.get_run(run_id)
        if not run:
            raise HTTPException(404, f"no such run: {run_id}")
        return run

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str):
        return _run_or_404(run_id)

    # The same answer the MCP `diagnose_run` tool returns: one local read of the record,
    # its events and its log tail, instead of an agent's five-call reconstruction of them.
    @app.get("/api/runs/{run_id}/diagnosis")
    def run_diagnosis(run_id: str):
        return diagnose.diagnose_run(store, _run_or_404(run_id))

    @app.post("/api/runs/{run_id}/cancel")
    def cancel(run_id: str):
        _run_or_404(run_id)
        try:
            return manager.cancel(run_id)
        except RunRefused as e:
            raise HTTPException(409, str(e))

    @app.post("/api/runs/{run_id}/pause")
    def pause(run_id: str):
        _run_or_404(run_id)
        try:
            return manager.pause(run_id)
        except RunRefused as e:
            raise HTTPException(409, str(e))

    @app.post("/api/runs/{run_id}/resume")
    def resume(run_id: str):
        _run_or_404(run_id)
        try:
            return manager.resume(run_id)
        except RunRefused as e:
            raise HTTPException(409, str(e))

    @app.get("/api/runs/{run_id}/log")
    def log(run_id: str, since: int = 0):
        run = _run_or_404(run_id)
        path = Path(run["log_path"])
        data = path.read_bytes() if path.exists() else b""
        # F-217: the raw log can echo credentials (driver env, tokens, URLs with logins);
        # the MCP tool redacts line-by-line and this REST route must too. `offset` stays
        # the RAW byte count so incremental polling (`since`) keeps working.
        text = "\n".join(diagnose.redact(line)
                         for line in data[since:].decode(errors="replace").splitlines())
        return {"offset": len(data), "text": text,
                "running": run["state"] in ("queued", "running", "pausing", "paused"),
                "returncode": run["returncode"]}

    @app.get("/api/runs/{run_id}/events")
    def events(run_id: str, since: int = 0):
        _run_or_404(run_id)
        return events_snapshot(store, run_id, since)

    @app.get("/api/runs/{run_id}/events/stream")
    async def stream(run_id: str, since: int = 0):
        _run_or_404(run_id)
        return StreamingResponse(stream_events(bus, store, run_id, since),
                                 media_type="text/event-stream")

    @app.get("/api/runs/{run_id}/artifacts")
    def artifacts(run_id: str):
        run = _run_or_404(run_id)
        root = artifacts_root(run)
        if not root.exists():
            return []
        return [{"path": str(p.relative_to(root)), "bytes": p.stat().st_size}
                for p in sorted(root.rglob("*")) if p.is_file()]

    @app.get("/api/runs/{run_id}/inventory")
    def inventory(run_id: str):
        return build_inventory(store, _run_or_404(run_id))

    @app.get("/api/runs/{run_id}/artifacts/file")
    def artifact_file(run_id: str, path: str):
        run = _run_or_404(run_id)
        f = evidence.servable_artifact(artifacts_root(run), path)
        if f is None:
            raise HTTPException(404, "no such artifact")
        return FileResponse(f, filename=f.name)

    # ---- competition lifecycle (the management panel) ----

    def _range_or_404(key: str):
        for rng in build_ranges(store):
            if rng["key"] == key:
                return rng
        raise HTTPException(404, f"no such range: {key}")

    @app.get("/api/competition")
    def competition(range: str = ""):
        if not range:
            raise HTTPException(400, "range key required")
        return status_for_range(store, _range_or_404(range))

    # ---- reset requests (pushed by the deployed portals) ----

    class OpsBody(BaseModel):
        requests: list[dict] = []

    # F-60: an unauthenticated caller's body used to be fully decoded and validated by
    # FastAPI before the token check ran (a 2 MiB push cost a full parse before the 401).
    # The token is now checked first and the body is read only after it passes, capped.
    OPS_BODY_MAX = 64 * 1024

    @app.post("/api/ops/requests")
    async def ops_requests(request: Request):
        # The global bearer middleware deliberately skips /api/ops: a deployed portal
        # presents its own per-range token instead (the dashboard minted it at submit).
        # F-209: the Bearer scheme is required here too — a bare token is not a credential.
        scheme, _, credential = (request.headers.get("authorization") or "").partition(" ")
        token = credential.strip() if scheme.lower() == "bearer" else ""
        rng = store.range_for_token(token)
        if rng is None:
            raise HTTPException(401, "unknown ops token")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > OPS_BODY_MAX:
                raise HTTPException(413, "ops request body too large")
            body.extend(chunk)
        try:
            ops = OpsBody.model_validate(json.loads(bytes(body)))
        except (ValueError, ValidationError):
            # ValueError covers JSONDecodeError (pydantic's ValidationError subclasses it);
            # 422 matches what FastAPI returned when it parsed the body itself.
            raise HTTPException(422, "invalid ops request body") from None
        statuses = store.upsert_requests(rng["range_key"], rng["comp_id"],
                                         ops.requests or [])
        return {"statuses": statuses}

    @app.get("/api/requests")
    def requests_list():
        return store.list_requests()

    @app.post("/api/requests/{req_id}/approve")
    def approve_request(req_id: int):
        req = store.get_request(req_id)
        if not req:
            raise HTTPException(404, f"no such request: {req_id}")
        if req["status"] not in ("pending", "failed"):
            raise HTTPException(409, "this request is no longer waiting for approval")
        if not req["team"] or not req["box"]:
            raise HTTPException(409, "a reset request needs a team and box target")
        # Claim BEFORE submitting: two concurrent approvals both passed the status read and
        # submitted two redeploys for one request (the first approved_run was orphaned).
        if not store.claim_request(req_id):
            raise HTTPException(409, "this request is already being executed")
        try:
            key = str(Path(req["range_key"]).resolve())
            rng = next((rng for rng in build_ranges(store)
                        if rng["key"] == key and rng["comp_id"] == req["comp_id"]), None)
            origin = origin_run(rng) if rng else None
            engine_ref = (origin or {}).get("engine_ref") or config.default_engine_ref()
            run = manager.submit(req["comp_id"], "redeploy", engine_ref,
                                 {"mode": "reset", "boxes": req["box"], "teams": req["team"],
                                  "comp_dir": key})
        except RunRefused as e:
            # Put it back in the queue: the refusal is a state to retry (the range was still
            # deploying, retired, ...), not a verdict on the request itself.
            store.set_request_status(req_id, req["status"])
            raise HTTPException(409, str(e))
        except Exception:
            # Any other failure (a bad range record, a DB error) must not strand the request
            # `approved` with no run: restore it and let the caller see the 500.
            store.set_request_status(req_id, req["status"])
            raise
        store.set_request_status(req_id, "approved", approved_run=run["id"])
        # A fast driver failure can finish the redeploy before this line links its run id:
        # _finish then found no request to resolve and the request sat `approved` forever.
        # Resolve from the run's terminal state here (the conditional update makes this safe
        # if _finish already resolved it).
        finished = store.get_run(run["id"])
        if finished and finished["state"] in ("succeeded", "failed", "cancelled"):
            store.resolve_request_if_approved(
                req_id, "done" if finished["state"] == "succeeded" else "failed")
        return store.get_request(req_id)

    @app.post("/api/requests/{req_id}/deny")
    def deny_request(req_id: int):
        req = store.get_request(req_id)
        if not req:
            raise HTTPException(404, f"no such request: {req_id}")
        if not store.deny_request(req_id):
            raise HTTPException(409, "this request is no longer waiting for a decision")
        return store.get_request(req_id)

    # MCP before the SPA catch-all (routes match in order)
    app.router.routes.extend(mcp_app.routes)

    dist = Path(__file__).resolve().parents[1] / "web" / "dist"
    if dist.is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}")
        def spa(path: str):
            if path.startswith("api/") or path.startswith("mcp"):
                raise HTTPException(404)
            # F-61: with the docs routes disabled these paths would otherwise fall through
            # to the SPA index (a soft 200); answer 404 so the schema's absence is explicit.
            if path in ("docs", "redoc", "openapi.json") or path.startswith("docs/"):
                raise HTTPException(404)
            f = dist / path
            if path and f.is_file() and dist in f.resolve().parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")

    return app

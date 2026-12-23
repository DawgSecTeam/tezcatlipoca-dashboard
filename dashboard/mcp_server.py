"""MCP surface: run control tools + push subscriptions (Streamable HTTP, /mcp).

watch_run subscribes the calling MCP session: from then on every stage/lifecycle event
for that run is pushed to the session as a log notification (structured data:
{type: "run_event", ...}) — the agent waits for the push instead of polling. Subscribing
replays the event cursor first (so a client that connects late misses nothing), and a run
that is already terminal returns its terminal event and closes: "wait for the push" must
not hang on a run torn by a restart."""

import asyncio
import json
import logging
from pathlib import Path

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types.version import MODERN_PROTOCOL_VERSIONS

from dashboard import diagnose, events, ranges
from dashboard.comps_api import COMP_ID_RE
from dashboard.runner import RunRefused

log = logging.getLogger(__name__)


def build_mcp(manager):
    mcp = MCPServer("tezcatlipoca-dashboard")
    store, bus = manager.store, manager.bus
    pumps = {}  # (session_id, run_id) -> task

    def _summary(comp_dir):
        compfile = (comp_dir / "Compfile").read_text() if (comp_dir / "Compfile").exists() else ""
        name = comp_dir.name
        scenario, difficulty = "", 0
        for line in compfile.splitlines():
            if line.startswith("name "):
                name = line[5:].strip()
            elif line.startswith("scenario "):
                scenario = line[9:].strip()
            elif line.startswith("difficulty "):
                try:
                    difficulty = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
        return {"id": comp_dir.name, "name": name, "scenario": scenario,
                "difficulty": difficulty}

    @mcp.tool()
    def list_comps() -> list:
        """List the competitions available to run (from the competitions repo)."""
        manager.ensure_repos()
        root = manager.comps_repo
        return [_summary(p) for p in sorted(root.iterdir())
                if p.is_dir() and (p / "Compfile").exists()]

    @mcp.tool()
    def get_comp(comp_id: str) -> dict:
        """One competition's summary plus its box/service/misconfig counts."""
        manager.ensure_repos()
        # The id is path-joined onto the competitions checkout: a separator or `..` read a
        # competition from OUTSIDE the checkout (the REST routes already regex-guard it).
        if not COMP_ID_RE.match(comp_id):
            raise ToolError(f"invalid competition id: {comp_id!r}")
        comp_dir = manager.comps_repo / comp_id
        if not (comp_dir / "Compfile").exists():
            raise ToolError(f"no such competition: {comp_id}")
        detail = _summary(comp_dir)
        for key, fname in (("boxes", "boxes.json"), ("services", "box_services.json"),
                           ("misconfigs", "box_vulns.json")):
            try:
                data = json.loads((comp_dir / fname).read_text())
                detail[key] = len(data) if isinstance(data, list) else sum(
                    len(v) for v in data.values()) if isinstance(data, dict) else 0
            except (OSError, ValueError):
                detail[key] = 0
        return detail

    @mcp.tool()
    def submit_run(comp_id: str, action: str, engine_ref: str = "", teams: int = 2,
                   platform: str = "", scoring_vmid: int = 0, team_identifiers: str = "",
                   engine_mgmt_ip: str = "", engine_node: str = "", team_node: str = "",
                   nodes: list[str] = [], params: dict = {}, ctx: Context = None) -> dict:
        """Queue a run: action is deploy|plan|verify|destroy|scrim|redeploy, or one of the
        competition-lifecycle kinds start|freeze|resume|end|delete_team (which act on the
        range's workspace). engine_ref pins the tezcatlipoca revision (branch/SHA/tag);
        empty means the service's own pin (config.DEFAULT_ENGINE_REF unless TEZ_ENGINE_REF overrides).
        `nodes` names the catalog nodes this run may deploy to (the engine gets them as its
        node list, not the .env); `engine_node`/`team_node` then pin within that list.
        `team_identifiers` ("130,131") and `engine_mgmt_ip` give THIS run its own team vmid
        block and management address, which is what lets two ranges of one competition
        coexist on a single node. Returns the run record."""
        p = dict(params or {})
        # Defaults, not overrides: an explicit params entry (a redeploy's teams selector, a
        # pinned scoring vmid) must survive the tool's own argument defaults.
        for key, val in (("teams", teams), ("platform", platform),
                         ("scoring_vmid", scoring_vmid),
                         ("team_identifiers", team_identifiers),
                         ("engine_mgmt_ip", engine_mgmt_ip),
                         ("engine_node", engine_node), ("team_node", team_node),
                         ("nodes", [str(n) for n in nodes] if nodes else None)):
            if val:
                p.setdefault(key, val)
        # Attribution (F-067): the /mcp request rides the same BearerAuth middleware, which
        # records the authenticated client on the request the transport attaches. A caller-
        # supplied name is dropped, never trusted: attribution is the transport's to give.
        p.pop("submitted_by", None)
        try:
            request = ctx.request_context.request if ctx is not None else None
        except (AttributeError, ValueError):
            request = None      # a directly-invoked tool, or a transport with no request meta
        client = getattr(getattr(request, "state", None), "client_name", "")
        if client:
            p["submitted_by"] = client
        try:
            return manager.submit(comp_id, action, engine_ref, p)
        except RunRefused as e:
            # ToolError, not ValueError: the SDK only forwards a ToolError's own text to the
            # client — anything else arrives as "Error executing tool submit_run" with the
            # reason swallowed, so a refused overlap looked like a crash (2026-10-14).
            log.warning("refused MCP %s %s: %s", comp_id, action, e)
            raise ToolError(f"refused: {e}") from e

    @mcp.tool()
    def list_runs(state: str = "") -> list:
        """Run records, newest first; optionally filter by state
        (queued|running|pausing|paused|succeeded|failed|cancelled)."""
        return store.list_runs(state=state or None)

    @mcp.tool()
    def get_run(run_id: str) -> dict:
        """One run's record: state, current stage, timings, result."""
        run = store.get_run(run_id)
        if not run:
            raise ToolError(f"no such run: {run_id}")
        return run

    @mcp.tool()
    async def watch_run(run_id: str, ctx: Context, since: int = 0) -> str:
        """Subscribe this MCP session to a run's events, replaying from `since` first.
        Stage and lifecycle events are pushed as notifications; a run that is already
        terminal returns its terminal event instead of promising a push that cannot come."""
        if not store.get_run(run_id):
            raise ToolError(f"no such run: {run_id}")
        key = (id(ctx.session), run_id)
        if key in pumps:
            return f"already watching {run_id}"
        # Subscribe BEFORE reading the cursor: anything published in between lands in the
        # queue and the pump skips it by sequence number, so no event can fall in the gap.
        queue = bus.subscribe(run_id)
        snap = events.snapshot(store, run_id, since)
        for event in snap["events"]:
            await ctx.session.send_log_message(
                level="info", data={"type": "run_event", "run_id": run_id, **event})
        if snap["closed"]:
            # The run is over and the stream has nothing left to send: say so instead of
            # holding the client on keepalives ("wait for the push" was a hang on a torn run).
            bus.unsubscribe(run_id, queue)
            terminal = next((e for e in reversed(snap["events"])
                             if events.is_terminal_event(e)), None)
            return (f"run {run_id} is already {snap['state']}: replayed "
                    f"{len(snap['events'])} event(s) through seq {snap['next']} and the "
                    f"stream is closed. Terminal event: "
                    f"{json.dumps(terminal) if terminal else 'none recorded'}")
        pumps[key] = asyncio.create_task(
            _pump(ctx.session, run_id, queue, snap["next"], key))
        era = getattr(ctx.session, "protocol_version", "")
        if era in MODERN_PROTOCOL_VERSIONS:
            # 2026-07-28 makes notifications/message a per-request opt-in riding the
            # request's own stream, and connection-scoped emitters deliver nothing —
            # the SDK drops the pump's sends silently. Say so instead of promising pushes.
            return (f"subscribed to {run_id} (replayed {len(snap['events'])} event(s)), but "
                    f"this session speaks {era}: the spec forbids connection-scoped "
                    "notifications, so stage pushes will NOT arrive. Reconnect with a "
                    "handshake-era session (an mcp ClientSession) or read the events through "
                    "the cursor: get_run_events(run_id, since=N).")
        return (f"subscribed to {run_id}; replayed {len(snap['events'])} event(s) from the "
                "cursor, further stage events will arrive as notifications")

    @mcp.tool()
    def unwatch_run(run_id: str, ctx: Context) -> str:
        """Stop receiving pushed events for a run."""
        task = pumps.pop((id(ctx.session), run_id), None)
        if task:
            task.cancel()
        return f"unsubscribed from {run_id}"

    @mcp.tool()
    def cancel_run(run_id: str) -> dict:
        """Cancel a running run (kills its process group; recoverable)."""
        try:
            return manager.cancel(run_id)
        except RunRefused as e:
            raise ToolError(f"refused: {e}") from e

    @mcp.tool()
    def pause_run(run_id: str) -> dict:
        """Hold a running deploy at its next phase boundary (only deploy has boundaries)."""
        try:
            return manager.pause(run_id)
        except RunRefused as e:
            raise ToolError(f"refused: {e}") from e

    @mcp.tool()
    def resume_run(run_id: str) -> dict:
        """Withdraw a pause request, or let a held deploy continue."""
        try:
            return manager.resume(run_id)
        except RunRefused as e:
            raise ToolError(f"refused: {e}") from e

    @mcp.tool()
    def get_run_log(run_id: str, since: int = 0) -> dict:
        """Run log tail from byte offset `since`: {offset, text}."""
        run = store.get_run(run_id)
        if not run:
            raise ToolError(f"no such run: {run_id}")
        data = Path(run["log_path"]).read_bytes() if Path(run["log_path"]).exists() else b""
        # F-217: the log can quote command lines or URLs carrying credentials (the driver
        # banner printed them before TEZ_REDACT_CONSOLE). Redact line-by-line before
        # returning — the MCP client must never receive a raw secret from the log file.
        text = data[since:].decode(errors="replace")
        redacted = "\n".join(diagnose.redact(line) for line in text.splitlines())
        return {"offset": len(data), "text": redacted}

    @mcp.tool()
    def get_run_events(run_id: str, since: int = 0) -> dict:
        """Events after sequence number `since`: {next, events, closed, state}.
        `closed` means the run is terminal and no further event will ever arrive."""
        if not store.get_run(run_id):
            raise ToolError(f"no such run: {run_id}")
        return events.snapshot(store, run_id, since)

    @mcp.tool()
    def get_artifacts(run_id: str) -> list:
        """Collected evidence/artifact files under the run's test folders."""
        run = store.get_run(run_id)
        if not run:
            raise ToolError(f"no such run: {run_id}")
        from dashboard.runner import artifacts_root
        root = artifacts_root(run)
        if not root.exists():
            return []
        return [{"path": str(p.relative_to(root)), "bytes": p.stat().st_size}
                for p in sorted(root.rglob("*")) if p.is_file()]

    # The question an operator actually asks an agent ("why did this fail?") answered from
    # one local read: record + events + the run log's last whole lines, with the failing line
    # quoted and its offset. It collapses the list_runs -> get_run -> get_run_log ->
    # get_run_events -> get_artifacts chain into one call.
    @mcp.tool()
    def diagnose_run(run_id: str) -> dict:
        """Why a run failed or what it is doing: headline, first cause (the log line and its
        offset), findings with next steps, and the facts behind them. No model, no polling."""
        run = store.get_run(run_id)
        if not run:
            raise ToolError(f"no such run: {run_id}")
        return diagnose.diagnose_run(store, run)

    @mcp.tool()
    def diagnose_range(range_id: str) -> dict:
        """A range's triage answer: state, teardown progress, kept templates and the newest
        run's cause. `range_id` is the range's opaque id (`range-…`) or its workspace path."""
        try:
            key = str(Path(range_id).resolve())
        except OSError:
            key = None
        rng = next((r for r in ranges.build_ranges(store)
                    if r["id"] == range_id or (key and r["key"] == key)), None)
        if rng is None:
            raise ToolError(f"no such range: {range_id}")
        return diagnose.diagnose_range(store, rng)

    async def _pump(session, run_id, queue, since=0, key=None):
        try:
            while True:
                event = await queue.get()
                if event.get("seq", 0) <= since:
                    continue                  # the subscribe replay already delivered it
                since = event.get("seq", since)
                await session.send_log_message(
                    level="info", data={"type": "run_event", "run_id": run_id, **event})
                if events.is_terminal_event(event):
                    return                    # the run is over: stop waiting for a next event
        except asyncio.CancelledError:
            pass
        except Exception:  # a dead session must never kill the run or the service
            log.warning("MCP event pump for %s stopped", run_id, exc_info=True)
        finally:
            if key is not None:
                pumps.pop(key, None)

    return mcp

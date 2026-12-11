"""Security-assessment regressions for the run path (2026-12-11 assessment).

Covered findings (dashboard half): F-069 run-param workspace escape, F-070 restart secret
residue, F-094 orphaned driver process groups, F-095 event-stream replay/terminal close,
F-096 crash-safe reconciliation, F-056 team passwords in the run-log scrubber, F-058 secret
members of an evidence archive never being servable.
"""

import asyncio
import json
import os
import signal
from pathlib import Path
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from dashboard import evidence
from dashboard import events as events_mod
from dashboard import runner as runner_mod
from dashboard.events import EventBus
from dashboard.mcp_server import build_mcp
from dashboard.runner import RunManager, RunRefused, build_command
from dashboard.store import Store

ADMIN = "PLACEHOLDER-ADMIN-PW-0001"
TEAM = "PLACEHOLDER-TEAM101-PW-0007"


# ── shared fixtures ──────────────────────────────────────────────────────────────────────

def _store(tmp_path):
    return Store(tmp_path / "data" / "dashboard.sqlite3")


def _submitting_manager(tmp_path, monkeypatch):
    """A manager whose submit() runs its checks and queues a row, without repos/drivers."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(RunManager, "ensure_repos", lambda self: None)
    monkeypatch.setattr(RunManager, "refresh_comps", lambda self: None)
    monkeypatch.setattr(RunManager, "_run", lambda self, *a, **k: None)
    monkeypatch.setattr("dashboard.runner.missing_driver_deps", lambda: [])
    comps = tmp_path / "data" / "competitions"
    (comps / "comp-a").mkdir(parents=True)
    (comps / "comp-a" / "Compfile").write_text("name comp-a\n")
    store = _store(tmp_path)
    mgr = RunManager(store, EventBus())
    mgr.comps_repo = comps
    mgr.runs_dir = tmp_path / "data" / "runs"
    mgr.runs_dir.mkdir(parents=True)
    return store, mgr


def _reconcile_manager(tmp_path, monkeypatch):
    """A manager whose orphans are per-run dirs under the test's data dir."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    store = _store(tmp_path)
    mgr = RunManager(store, EventBus())
    mgr.runs_dir.mkdir(parents=True, exist_ok=True)
    # git worktree prune would reach for a repo the fixture does not have
    monkeypatch.setattr(runner_mod.subprocess, "run", lambda *a, **k: None)
    return store, mgr


def _orphan(tmp_path, store, rid, action="deploy", state="running", pid=None, pgid=None,
            resources=None, log="driver output\n"):
    run_dir = tmp_path / "data" / "runs" / rid
    ws = run_dir / "comp"
    ws.mkdir(parents=True)
    (ws / "Compfile").write_text("name comp-a\n")
    (ws / "estate-state.json").write_text(json.dumps({
        "identity": {"comp_name": "comp-a", "run_id": rid},
        "secrets": {"admin_password": ADMIN, "box_password": "PLACEHOLDER-BOX-PW-0004",
                    "teams": {"team101": {"identifier": 101, "password": TEAM}}},
        "resources": resources or [],
        "run": {}}))
    log_path = run_dir / "run.log"
    log_path.write_text(log)
    record = store.create_run(rid, "comp-a", action, "main", {}, run_dir, log_path)
    fields = {"state": state}
    if pid is not None:
        fields["pid"] = pid
    if pgid is not None:
        fields["pgid"] = pgid
    store.update_run(rid, **fields)
    return record


def _fake_submit(manager, monkeypatch):
    """Record submits; return a linked reclaim run id."""
    submitted = []

    def submit(comp_id, action, engine_ref=None, params=None):
        submitted.append((comp_id, action, engine_ref, params))
        return {"id": f"run-reclaim-{len(submitted)}", "action": action}

    monkeypatch.setattr(manager, "submit", submit)
    return submitted


def _reclaim_events(store, run_id):
    _, events = store.get_events(run_id, 0)
    return [e for e in events if e.get("auto_reclaim_run")]


# ── F-069: run-param workspace escape ────────────────────────────────────────────────────

def test_extra_args_may_not_carry_a_runner_owned_flag():
    for flag in ("--comp-dir", "--engine-ip", "--teams", "--scoring-vmid",
                 "--team-identifiers", "--nodes", "--platform"):
        with pytest.raises(RunRefused):
            build_command("plan", "c", "/ws", {"extra_args": [flag, "x"]})
        with pytest.raises(RunRefused):
            build_command("plan", "c", "/ws", {"extra_args": [f"{flag}=x"]})
    # argparse accepts unambiguous long-option PREFIXES (`--comp-d` sets comp_dir), so the
    # deny list must too, or the check is bypassable with one letter fewer.
    for abbreviation in ("--comp-d", "--engine-i=10.0.0.99", "--scor", "--team-i", "--nod"):
        with pytest.raises(RunRefused):
            build_command("plan", "c", "/ws", {"extra_args": [abbreviation]})
    # the documented harness knobs still ride through verbatim
    cmd = build_command("scrim", "c", "/ws", {"extra_args": ["--red-storage", "pool-a"]})
    assert cmd[-2:] == ["--red-storage", "pool-a"]


def test_submit_refuses_extra_args_that_steer_the_workspace(tmp_path, monkeypatch):
    store, mgr = _submitting_manager(tmp_path, monkeypatch)
    before = store.list_runs()
    with pytest.raises(RunRefused) as refused:
        mgr.submit("comp-a", "plan", "main",
                   {"extra_args": ["--comp-dir", "/victim/comp"]})
    assert "--comp-dir" in str(refused.value)
    with pytest.raises(RunRefused):
        mgr.submit("comp-a", "plan", "main", {"extra_args": ["--engine-ip=10.0.0.99"]})
    assert store.list_runs() == before, "a refused submit must not leave a run record"


def test_a_competition_id_must_be_one_path_component(tmp_path, monkeypatch):
    store, mgr = _submitting_manager(tmp_path, monkeypatch)
    for bad in ("../../etc", "a/b", "..", "/abs/comp", "", "x" * 65):
        with pytest.raises(RunRefused) as refused:
            mgr.submit(bad, "plan", "main", {})
        assert "invalid competition id" in str(refused.value), bad
    assert store.list_runs() == []


def test_an_honest_cross_range_comp_dir_is_still_refused(tmp_path, monkeypatch):
    """The guard F-069 bypassed: a comp_dir owned by another competition is refused."""
    _, mgr = _submitting_manager(tmp_path, monkeypatch)
    victim = tmp_path / "data" / "runs" / "run-victim" / "comp"
    victim.mkdir(parents=True)
    (victim / "Compfile").write_text("name other\n")
    (victim / "estate-state.json").write_text(json.dumps(
        {"identity": {"comp_name": "other", "run_id": "run-victim"}}))
    with pytest.raises(RunRefused) as refused:
        mgr.submit("comp-a", "verify", "main", {"comp_dir": str(victim)})
    assert "does not belong to competition comp-a" in str(refused.value)


def test_mcp_get_comp_refuses_traversal_and_bad_ids(tmp_path, monkeypatch):
    _, mgr = _submitting_manager(tmp_path, monkeypatch)
    mcp = build_mcp(mgr)
    outside = tmp_path / "outside" / "victim"
    outside.mkdir(parents=True)
    (outside / "Compfile").write_text("name victim\n")

    async def body():
        for bad in (str(outside), "../outside/victim", "a/b"):
            with pytest.raises(ToolError) as refused:
                await mcp.call_tool("get_comp", {"comp_id": bad})
            assert "invalid competition id" in str(refused.value), bad
    asyncio.run(body())


def test_mcp_submit_run_refuses_traversal_and_runner_flags(tmp_path, monkeypatch):
    _, mgr = _submitting_manager(tmp_path, monkeypatch)
    mcp = build_mcp(mgr)

    async def body():
        with pytest.raises(ToolError) as refused:
            await mcp.call_tool("submit_run", {"comp_id": "../outside", "action": "plan"})
        assert "invalid competition id" in str(refused.value)
        with pytest.raises(ToolError) as refused:
            await mcp.call_tool("submit_run", {
                "comp_id": "comp-a", "action": "plan",
                "params": {"extra_args": ["--comp-dir", "/victim/comp"]}})
        assert "--comp-dir" in str(refused.value)
    asyncio.run(body())


# ── F-070/F-056: restart residue, secret modes, team-password scrub ──────────────────────

def test_run_dir_and_run_log_are_private_from_creation(tmp_path, monkeypatch):
    db = tmp_path / "data" / "dashboard.sqlite3"
    _, mgr = _submitting_manager(tmp_path, monkeypatch)
    record = mgr.submit("comp-a", "plan", "main", {"teams": 1})
    run_dir, log = Path(record["run_dir"]), Path(record["log_path"])
    assert (run_dir.stat().st_mode & 0o777) == 0o700
    assert (log.stat().st_mode & 0o777) == 0o600
    assert (db.stat().st_mode & 0o777) == 0o600


def test_the_driver_env_asks_for_a_redacted_console():
    assert RunManager(store=None, bus=None)._driver_env()["TEZ_REDACT_CONSOLE"] == "1"


def test_reconcile_scrubs_the_orphan_log_including_team_passwords(tmp_path, monkeypatch):
    store, mgr = _reconcile_manager(tmp_path, monkeypatch)
    _fake_submit(mgr, monkeypatch)
    record = _orphan(tmp_path, store, "run-orphan",
                     log=f"banner admin={ADMIN}\nteam101={TEAM}\n")
    os.chmod(record["log_path"], 0o644)
    assert mgr.reconcile_orphans() == ["run-orphan"]
    text = Path(record["log_path"]).read_text()
    assert ADMIN not in text and TEAM not in text
    assert "<redacted>" in text
    assert (Path(record["log_path"]).stat().st_mode & 0o777) == 0o600


def test_reconcile_releases_the_orphan_worktree_and_its_secret_copies(tmp_path, monkeypatch):
    store, mgr = _reconcile_manager(tmp_path, monkeypatch)
    _fake_submit(mgr, monkeypatch)
    record = _orphan(tmp_path, store, "run-orphan")
    worktree = Path(record["run_dir"]) / "engine"
    worktree.mkdir()
    (worktree / ".env").write_text("TEZ_PROXMOX_API_TOKEN=estate-token\n")
    (worktree / "proxmox").write_text("PRIVATE KEY\n")
    assert mgr.reconcile_orphans() == ["run-orphan"]
    assert not (worktree / ".env").exists()
    assert not (worktree / "proxmox").exists()
    assert not worktree.exists(), "the orphan's engine worktree is run scratch"


# ── F-094: an orphaned driver must not race the reclaim ─────────────────────────────────

def test_reconcile_sigkills_the_recorded_process_group_before_reclaiming(tmp_path, monkeypatch):
    store, mgr = _reconcile_manager(tmp_path, monkeypatch)
    order = []
    _orphan(tmp_path, store, "run-orphan", pid=4321, pgid=4321)
    monkeypatch.setattr(runner_mod.os, "killpg",
                        lambda pgid, sig: order.append(("kill", pgid, sig)))
    monkeypatch.setattr(runner_mod.os, "kill",
                        lambda pid, sig: (_ for _ in ()).throw(ProcessLookupError))

    def submit(*_a, **_k):
        order.append(("submit",))
        return {"id": "run-reclaim-1", "action": "destroy"}
    monkeypatch.setattr(mgr, "submit", submit)

    mgr.reconcile_orphans()
    kill_at = order.index(("kill", 4321, signal.SIGKILL))
    submit_at = order.index(("submit",))
    assert kill_at < submit_at, "the kill must precede the reclaim"
    row = store.get_run("run-orphan")
    assert row["terminated_pid"] == 4321
    assert row["reclaim_state"] == "submitted" and row["reclaim_run"] == "run-reclaim-1"


def test_a_driver_that_survives_the_kill_leaves_the_reclaim_manual(tmp_path, monkeypatch):
    store, mgr = _reconcile_manager(tmp_path, monkeypatch)
    submitted = _fake_submit(mgr, monkeypatch)
    mgr.orphan_kill_grace = 0
    _orphan(tmp_path, store, "run-orphan", pid=4321, pgid=4321)
    monkeypatch.setattr(runner_mod.os, "killpg", lambda pgid, sig: None)
    monkeypatch.setattr(runner_mod.os, "kill", lambda pid, sig: None)   # still alive

    mgr.reconcile_orphans()
    assert submitted == [], "a live driver still owns the workspace the reclaim rewrites"
    row = store.get_run("run-orphan")
    assert row["reclaim_state"] == "manual"
    assert "survived SIGKILL" in row["error"] and "manual intervention" in row["error"]


# ── F-096: reconciliation is crash-safe/resumable ───────────────────────────────────────

def test_a_crash_before_the_reclaim_is_resumed_by_the_next_start(tmp_path, monkeypatch):
    store, mgr = _reconcile_manager(tmp_path, monkeypatch)
    submitted = _fake_submit(mgr, monkeypatch)
    _orphan(tmp_path, store, "run-orphan")

    def crash(*_a, **_k):
        raise SystemExit("service dies inside the reconcile window")

    monkeypatch.setattr(mgr, "_auto_reclaim", crash)
    with pytest.raises(SystemExit):
        mgr.reconcile_orphans()
    row = store.get_run("run-orphan")
    assert row["state"] == "failed" and row["reclaim_state"] == "pending", \
        "the intent must be persisted before the reclaim acts"

    # Next start: the row is terminal (not an orphan), but its intent is resumed.
    monkeypatch.setattr(mgr, "_auto_reclaim", RunManager._auto_reclaim.__get__(mgr))
    mgr.reconcile_orphans()
    row = store.get_run("run-orphan")
    assert len(submitted) == 1
    assert row["reclaim_state"] == "submitted" and row["reclaim_run"] == "run-reclaim-1"
    assert len(_reclaim_events(store, "run-orphan")) == 1

    # And a third start neither re-submits nor re-announces it.
    mgr.reconcile_orphans()
    assert len(submitted) == 1
    assert len(_reclaim_events(store, "run-orphan")) == 1


def test_a_reclaim_whose_destroy_already_exists_is_adopted_not_duplicated(tmp_path, monkeypatch):
    """The other crash window: `submit` returned but the journal update never landed.

    The next start finds the pending intent AND the destroy run it submitted; it must link
    that run, not tear the workspace down a second time.
    """
    store, mgr = _reconcile_manager(tmp_path, monkeypatch)
    record = _orphan(tmp_path, store, "run-deploy")
    ws = Path(record["run_dir"]) / "comp"
    crashed_dir = tmp_path / "data" / "runs" / "run-destroy"
    crashed_dir.mkdir(parents=True)
    store.create_run("run-destroy", "comp-a", "destroy", "main",
                     {"_destroy_comp_dir": str(ws)}, crashed_dir, crashed_dir / "run.log")
    store.update_run("run-destroy", state="queued")

    submitted = []

    def submit(comp_id, action, engine_ref=None, params=None):
        run_id = f"run-reclaim-{len(submitted) + 1}"
        submitted.append(run_id)
        run_dir = tmp_path / "data" / "runs" / run_id
        run_dir.mkdir(parents=True)
        store.create_run(run_id, comp_id, action, engine_ref, params or {}, run_dir, None)
        return {"id": run_id, "action": action}

    monkeypatch.setattr(mgr, "submit", submit)
    mgr.reconcile_orphans()
    run = store.get_run("run-deploy")
    assert run["reclaim_state"] == "submitted"
    assert run["reclaim_run"] == submitted[0], "the crash-left destroy is the reclaim"
    assert len(submitted) == 1, "no second teardown of the same workspace"


# ── F-095: event-stream replay + terminal close ─────────────────────────────────────────

def _run_with_events(store, tmp_path, rid, state, event_count=3):
    run_dir = tmp_path / "data" / "runs" / rid
    run_dir.mkdir(parents=True)
    store.create_run(rid, "comp-a", "deploy", "main", {}, run_dir, run_dir / "run.log")
    for n in range(1, event_count + 1):
        store.add_event(rid, "stage", stage=f"phase {n}/8")
    store.update_run(rid, state=state)


def test_snapshot_exposes_the_whole_event_list_and_closed_flag(tmp_path):
    store = _store(tmp_path)
    _run_with_events(store, tmp_path, "run-live", "running")
    _run_with_events(store, tmp_path, "run-torn", "failed")
    live = events_mod.snapshot(store, "run-live")
    assert [e["seq"] for e in live["events"]] == [1, 2, 3] and live["closed"] is False
    torn = events_mod.snapshot(store, "run-torn", since=1)
    assert [e["seq"] for e in torn["events"]] == [2, 3]
    assert torn["closed"] is True and torn["state"] == "failed"


def test_stream_replays_the_cursor_and_ends_on_a_terminal_run(tmp_path):
    store = _store(tmp_path)
    _run_with_events(store, tmp_path, "run-torn", "failed")

    async def body():
        return [frame async for frame in events_mod.stream(
            EventBus(), store, "run-torn", since=1)]
    frames = asyncio.run(body())
    payloads = [json.loads(f.removeprefix("data: ").strip()) for f in frames]
    assert [p["seq"] for p in payloads] == [2, 3], "the stored events are replayed first"

    async def late():
        return [frame async for frame in events_mod.stream(
            EventBus(), store, "run-torn", since=3)]
    assert asyncio.run(late()) == [], "a subscriber past the last event is closed, not held"


class _FakeSession:
    protocol_version = "2025-06-18"

    def __init__(self):
        self.logs = []

    async def send_log_message(self, level="info", data=None):
        self.logs.append(data)


def _ctx(session):
    return SimpleNamespace(session=session)


def test_watch_run_returns_the_terminal_event_for_a_torn_run(tmp_path, monkeypatch):
    store, mgr = _submitting_manager(tmp_path, monkeypatch)
    _run_with_events(store, tmp_path, "run-torn", "failed")
    store.add_event("run-torn", "state",
                    data={"state": "failed", "orphaned": True, "error": "orphaned"})
    mcp = build_mcp(mgr)
    session = _FakeSession()

    async def body():
        return await mcp.call_tool("watch_run", {"run_id": "run-torn"},
                                   context=_ctx(session))
    result = asyncio.run(body())
    text = result.content[0].text
    assert "already failed" in text and "stream is closed" in text
    assert "orphaned" in text, "the returned terminal event carries the torn-run truth"
    pushed = [d for d in session.logs if d and d.get("type") == "run_event"]
    assert any(d.get("state") == "failed" and d.get("orphaned") is True for d in pushed)


def test_watch_run_replays_missed_events_and_pushes_the_terminal_one(tmp_path, monkeypatch):
    store, mgr = _submitting_manager(tmp_path, monkeypatch)
    _run_with_events(store, tmp_path, "run-live", "running", event_count=2)
    def emit(run_id, kind, stage="", data=None):
        event = store.add_event(run_id, kind, stage=stage, data=data)
        mgr.bus.publish(run_id, event)
        return event
    mgr._emit = emit
    mcp = build_mcp(mgr)
    session = _FakeSession()

    async def body():
        await mcp.call_tool("watch_run", {"run_id": "run-live", "since": 1},
                            context=_ctx(session))
        replayed = [d for d in session.logs if d and d.get("type") == "run_event"]
        assert [d["seq"] for d in replayed] == [2], "the cursor replay starts at `since`+1"
        mgr._emit("run-live", "stage", stage="phase 3/8")
        mgr._emit("run-live", "lifecycle", data={"state": "failed", "returncode": 1})
        store.update_run("run-live", state="failed")
        for _ in range(200):
            await asyncio.sleep(0.01)
            if any(d.get("kind") == "lifecycle" and d.get("state") == "failed"
                   for d in session.logs if d):
                break
    asyncio.run(body())
    assert any(d.get("stage") == "phase 3/8" for d in session.logs if d)
    assert any(d.get("state") == "failed" for d in session.logs if d)
    assert all(d.get("run_id") == "run-live" for d in session.logs if d)


def test_get_run_events_reports_closed(tmp_path, monkeypatch):
    store, mgr = _submitting_manager(tmp_path, monkeypatch)
    _run_with_events(store, tmp_path, "run-torn", "failed")
    mcp = build_mcp(mgr)

    async def body():
        return await mcp.call_tool("get_run_events", {"run_id": "run-torn"})
    result = asyncio.run(body())
    payload = json.loads(result.content[0].text)
    assert payload["closed"] is True and payload["state"] == "failed"
    assert len(payload["events"]) == 3


def test_mcp_submit_run_records_the_authenticated_client(tmp_path, monkeypatch):
    """F-067: the MCP path must carry the same attribution the HTTP path records."""
    _, mgr = _submitting_manager(tmp_path, monkeypatch)
    captured = {}
    monkeypatch.setattr(
        mgr, "submit",
        lambda comp_id, action, engine_ref, params:
            captured.update(params=params) or {"id": "run-x"})
    mcp = build_mcp(mgr)
    ctx = SimpleNamespace(request_context=SimpleNamespace(
        request=SimpleNamespace(state=SimpleNamespace(client_name="lead"))))

    async def body():
        await mcp.call_tool("submit_run", {
            "comp_id": "comp-a", "action": "plan",
            "params": {"submitted_by": "spoofed"}}, context=ctx)
    asyncio.run(body())
    assert captured["params"]["submitted_by"] == "lead"


# ── F-058: secret evidence members are not servable ─────────────────────────────────────

def test_secret_evidence_members_are_never_servable(tmp_path):
    root = tmp_path / "evidence"
    allowed = {"REPORT.md": "# report", "scrim-1/run.log": "ok",
               "red/notebook.md": "notes"}
    forbidden = ("blue-1/scrim.env", ".jars/admin.jar", "keys/id_rsa.pem",
                 "creds/credentials.txt", "creds/passwords.json", ".env")
    for rel, text in allowed.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    for rel in forbidden:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("SECRET")
    for rel in allowed:
        assert evidence.servable_artifact(root, rel) == (root / rel).resolve()
    for rel in forbidden + ("../outside.txt", "no-such.md"):
        assert evidence.servable_artifact(root, rel) is None, rel


# ── F-095/F-058 at the HTTP boundary (app.py hooks) ─────────────────────────────────────

@pytest.fixture()
def http_client(tmp_path, monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED", "1")
    monkeypatch.delenv("TEZ_DASHBOARD_TOKENS", raising=False)
    monkeypatch.setattr(RunManager, "ensure_repos", lambda self: None)
    monkeypatch.setattr(RunManager, "refresh_comps", lambda self: None)
    from fastapi.testclient import TestClient
    from dashboard.app import create_app
    return TestClient(create_app())


def _seed_http_run(run_id, files=None):
    from dashboard import config
    data = config.data_dir()
    run_dir = data / "runs" / run_id
    (run_dir / "comp").mkdir(parents=True, exist_ok=True)
    root = run_dir / "comp" / ".automated-tests"
    for rel, text in (files or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    store = Store(data / "dashboard.sqlite3")
    store.create_run(run_id, "mini", "deploy", "main", {}, run_dir, run_dir / "run.log")
    return store, run_dir


def test_http_event_stream_replays_and_closes_on_a_terminal_run(http_client):
    store, _ = _seed_http_run("run-torn")
    for n in (1, 2, 3):
        store.add_event("run-torn", "stage", stage=f"phase {n}/8")
    store.update_run("run-torn", state="failed", error="orphaned")

    r = http_client.get("/api/runs/run-torn/events/stream", params={"since": 1})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    payloads = [json.loads(line[len("data: "):]) for line in r.text.splitlines()
                if line.startswith("data: ")]
    assert [p["seq"] for p in payloads] == [2, 3], "the cursor is replayed, not just keepalives"

    cursor = http_client.get("/api/runs/run-torn/events", params={"since": 1}).json()
    assert cursor["closed"] is True and cursor["state"] == "failed"


def test_http_artifact_file_refuses_secret_members(http_client):
    _seed_http_run("run-ev", {
        "set1/REPORT.md": "# report",
        "set1/blue-1/scrim.env": "TEAM_PW=secret",
        "set1/.jars/admin.jar": "session",
        "set1/red/key.pem": "PRIVATE KEY",
    })
    ok = http_client.get("/api/runs/run-ev/artifacts/file",
                         params={"path": "set1/REPORT.md"})
    assert ok.status_code == 200 and ok.text == "# report"
    for rel in ("set1/blue-1/scrim.env", "set1/.jars/admin.jar", "set1/red/key.pem"):
        r = http_client.get("/api/runs/run-ev/artifacts/file", params={"path": rel})
        assert r.status_code == 404, rel

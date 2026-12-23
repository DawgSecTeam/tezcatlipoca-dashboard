"""Regression tests for the 2026-12 audit findings fixed in runner/events/store/mcp_server.

Covered findings:
- F-206: MCP submit_run did not validate engine_ref (now validated at submit()'s top, so
  REST, MCP and internal auto-reclaim all go through the same check)
- F-207: two verify submissions for the same workspace could both be queued (range-writer
  mutual exclusion + _submit_lock covering the check-and-insert for all actions)
- F-208: driver command credentials leaked into the event snapshot and SSE stream (cmd
  redaction in runner._run + defense-in-depth redaction in events.snapshot/stream)
- F-217: MCP get_run_log returned unredacted log text
- F-224: run IDs used only 32 bits of UUID4 (now 64 bits + collision retry)
"""

import asyncio
import json
import threading
import uuid

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from dashboard import events
from dashboard.events import EventBus, _redact_cmd
from dashboard.mcp_server import build_mcp
from dashboard.runner import RunManager, RunRefused, _checked_engine_ref
from dashboard.store import RunIdCollision, Store


class _Bus:
    def publish(self, run_id, event):
        pass


def _manager(tmp_path, monkeypatch):
    """A RunManager with a deployed comp-a range (succeeded deploy + estate document)."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(RunManager, "ensure_repos", lambda self: None)
    monkeypatch.setattr(RunManager, "refresh_comps", lambda self: None)
    monkeypatch.setattr(RunManager, "_run", lambda self, *a, **k: None)
    monkeypatch.setattr("dashboard.runner.missing_driver_deps", lambda: [])
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, _Bus())
    mgr.comps_repo = tmp_path / "competitions"
    (mgr.comps_repo / "comp-a").mkdir(parents=True)
    (mgr.comps_repo / "comp-a" / "Compfile").write_text("name comp-a\n")
    run_dir = tmp_path / "data" / "runs" / "run-deploy"
    ws = run_dir / "comp"
    ws.mkdir(parents=True)
    (ws / "Compfile").write_text("name comp-a\n")
    (ws / "estate-state.json").write_text(json.dumps(
        {"identity": {"comp_name": "comp-a", "run_id": "run-deploy"},
         "resources": [{"kind": "engine", "node": "pve", "name": "scoring-engine",
                        "vmid": 900, "bridge": None, "tags": ["tezcatlipoca"], "at": "t"}]}))
    store.create_run("run-deploy", "comp-a", "deploy", "main", {"teams": 1}, run_dir,
                     run_dir / "run.log")
    store.update_run("run-deploy", state="succeeded", returncode=0)
    return mgr, store


# ── F-206: engine_ref validation at submit()'s top ──────────────────────────────────────


def test_checked_engine_ref_rejects_bad_patterns():
    """The same pattern app.py's checked_engine_ref enforces on the REST path."""
    for bad in ("-x", "--upload-pack=evil", ".hidden", "foo..bar", "foo//bar",
                "foo/", "foo.", "foo.lock", "foo@{bar}", "a b", "a;b", "a$b"):
        with pytest.raises(RunRefused, match="invalid engine_ref"):
            _checked_engine_ref(bad)


def test_checked_engine_ref_accepts_valid_refs():
    assert _checked_engine_ref("") == ""           # empty = service default
    assert _checked_engine_ref("main") == "main"
    assert _checked_engine_ref("v0.3.0") == "v0.3.0"
    assert _checked_engine_ref("feature/x-y_z.1") == "feature/x-y_z.1"
    assert _checked_engine_ref("a" * 40) == "a" * 40   # a SHA
    assert _checked_engine_ref("  main  ") == "main"    # stripped


def test_submit_refuses_a_dash_led_engine_ref(tmp_path, monkeypatch):
    """F-206: the MCP path reached submit() with no validation; a ref like
    --upload-pack=evil reached `git worktree add` as a positional arg (a leading dash
    parses as a git option)."""
    mgr, _ = _manager(tmp_path, monkeypatch)
    with pytest.raises(RunRefused, match="invalid engine_ref"):
        mgr.submit("comp-a", "deploy", "--upload-pack=evil", {"teams": 1})
    with pytest.raises(RunRefused, match="invalid engine_ref"):
        mgr.submit("comp-a", "deploy", "-x", {"teams": 1})


def test_submit_accepts_a_valid_engine_ref(tmp_path, monkeypatch):
    mgr, _ = _manager(tmp_path, monkeypatch)
    rec = mgr.submit("comp-a", "deploy", "main", {"teams": 1})
    assert rec["engine_ref"] == "main"
    sha = "b" * 40
    rec = mgr.submit("comp-a", "deploy", sha, {"teams": 1})
    assert rec["engine_ref"] == sha


def test_mcp_submit_run_refuses_a_bad_engine_ref(tmp_path, monkeypatch):
    """F-206 (MCP half): the tool converts RunRefused to ToolError; verify the validation
    actually fires on the MCP path, not just the REST path."""
    mgr, _ = _manager(tmp_path, monkeypatch)
    mcp = build_mcp(mgr)

    async def body():
        with pytest.raises(ToolError, match="invalid engine_ref"):
            await mcp.call_tool("submit_run", {
                "comp_id": "comp-a", "action": "deploy",
                "engine_ref": "--upload-pack=evil", "teams": 1})
    asyncio.run(body())


# ── F-208: credential redaction in cmd (runner + events) ────────────────────────────────


def test_redact_cmd_handles_both_flag_forms():
    for flag in ("--api-token", "--password", "--token", "--secret", "--api-key",
                 "--passwd"):
        assert _redact_cmd([flag, "value"]) == [flag, "<redacted>"]
        assert _redact_cmd([f"{flag}=value"]) == [f"{flag}=<redacted>"]
    # Non-credential flags and values pass through untouched
    assert _redact_cmd(["--foo", "bar", "--comp-dir", "/ws"]) == \
        ["--foo", "bar", "--comp-dir", "/ws"]
    # A credential flag as the LAST element (no value follows) is left as-is
    assert _redact_cmd(["--api-token"]) == ["--api-token"]


def test_run_emits_redacted_cmd_in_event_and_log(tmp_path, monkeypatch):
    """F-208 (runner.py half): the driver command can carry caller-supplied credentials
    via extra_args. The lifecycle event's `cmd` and the run log's `$ ...` line must be
    redacted — the driver still receives the real command via Popen."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr("dashboard.runner.missing_driver_deps", lambda: [])
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, EventBus())
    mgr.data = tmp_path / "data"
    mgr.runs_dir = mgr.data / "runs"
    mgr.runs_dir.mkdir(parents=True, exist_ok=True)

    run_dir = mgr.runs_dir / "run-test"
    ws = run_dir / "comp"
    ws.mkdir(parents=True)
    log_path = run_dir / "run.log"
    log_path.touch()

    params = {"teams": 1, "extra_args": ["--api-token", "supersecret123"]}
    record = store.create_run("run-test", "comp-a", "deploy", "main", params,
                              run_dir, log_path)

    # Mock _run's heavy dependencies so it executes the emit + log-write path only.
    monkeypatch.setattr(mgr, "_cancel_requested", lambda rid: False)
    monkeypatch.setattr(mgr, "_workspace", lambda rec, src: ws)
    monkeypatch.setattr(mgr, "_provision_worktree",
                        lambda wt, ref, rd: {"ref": "main", "commit": "a" * 40})
    monkeypatch.setattr(mgr, "_run_nodes_file", lambda p, rd: None)
    monkeypatch.setattr(mgr, "_driver_env", lambda p, rd: {})
    monkeypatch.setattr(mgr, "_track_stages", lambda *a: None)
    monkeypatch.setattr(mgr, "_finish", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "_range_retired", lambda rec: False)
    monkeypatch.setattr("dashboard.runner.config.public_url", lambda: "")
    monkeypatch.setattr("dashboard.runner.workspaces.release", lambda *a, **k: None)

    class _FakeProc:
        pid = 12345

        def poll(self):
            return 0

        def wait(self):
            return 0

    monkeypatch.setattr("dashboard.runner.subprocess.Popen",
                        lambda *a, **k: _FakeProc())
    monkeypatch.setattr("dashboard.runner.subprocess.run", lambda *a, **k: None)

    mgr._run(record, tmp_path / "comp-src", "main")

    # The emitted lifecycle event must not carry the credential
    _, evts = store.get_events("run-test", 0)
    cmd_event = next(e for e in evts if e.get("cmd"))
    assert "supersecret123" not in json.dumps(cmd_event)
    assert "<redacted>" in json.dumps(cmd_event["cmd"])

    # The run log's `$ ...` line must not carry it either
    log_text = log_path.read_text()
    assert "supersecret123" not in log_text
    assert "<redacted>" in log_text

    # And events.snapshot() (defense-in-depth) also returns it redacted
    snap = events.snapshot(store, "run-test", 0)
    assert "supersecret123" not in json.dumps(snap)


def test_snapshot_redacts_an_unredacted_cmd(tmp_path):
    """F-208 (events.py half): even if a producer stores an unredacted cmd, snapshot()
    must redact it before serializing — defense-in-depth for the SSE/MCP readers."""
    store = Store(tmp_path / "db.sqlite3")
    run_dir = tmp_path / "run-test"
    run_dir.mkdir(parents=True)
    store.create_run("run-test", "comp-a", "deploy", "main", {}, run_dir,
                     run_dir / "run.log")
    # Simulate a producer that forgot to redact
    store.add_event("run-test", "lifecycle", data={
        "state": "running",
        "cmd": ["python", "driver.py", "--api-token", "supersecret123"],
    })
    snap = events.snapshot(store, "run-test", 0)
    blob = json.dumps(snap)
    assert "supersecret123" not in blob
    assert "<redacted>" in blob


def test_stream_redacts_an_unredacted_cmd(tmp_path):
    """F-208: the SSE stream must redact too, on both the replay and live-push paths."""
    store = Store(tmp_path / "db.sqlite3")
    run_dir = tmp_path / "run-test"
    run_dir.mkdir(parents=True)
    store.create_run("run-test", "comp-a", "deploy", "main", {}, run_dir,
                     run_dir / "run.log")
    store.add_event("run-test", "lifecycle", data={
        "state": "running",
        "cmd": ["python", "driver.py", "--api-token", "supersecret123"],
    })
    store.update_run("run-test", state="succeeded")  # terminal → stream closes after replay

    async def body():
        return [frame async for frame in events.stream(EventBus(), store, "run-test", 0)]

    frames = asyncio.run(body())
    blob = "".join(frames)
    assert "supersecret123" not in blob
    assert "<redacted>" in blob


# ── F-217: MCP get_run_log redaction ────────────────────────────────────────────────────


def test_mcp_get_run_log_redacts_credentials(tmp_path, monkeypatch):
    """F-217: the MCP get_run_log tool returned raw log text. A log line carrying
    `token=abc123def` must be redacted before it reaches the MCP client."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, EventBus())
    mgr.data = tmp_path / "data"
    mgr.runs_dir = mgr.data / "runs"
    mgr.runs_dir.mkdir(parents=True, exist_ok=True)

    run_dir = mgr.runs_dir / "run-test"
    run_dir.mkdir(parents=True)
    log_path = run_dir / "run.log"
    log_path.write_text("hello world\ntoken=abc123def\nmore text\n")
    store.create_run("run-test", "comp-a", "deploy", "main", {}, run_dir, log_path)

    mcp = build_mcp(mgr)
    result = asyncio.run(mcp.call_tool("get_run_log", {"run_id": "run-test"}))
    assert not result.is_error
    text = result.content[0].text
    assert "abc123def" not in text
    assert "<redacted>" in text
    # Non-credential lines pass through
    assert "hello world" in text and "more text" in text


# ── F-207: range-writer mutual exclusion + submit lock ──────────────────────────────────


def test_a_second_verify_is_refused_while_one_is_in_flight(tmp_path, monkeypatch):
    """F-207 (sequential): a verify submitted while another verify is queued/running on
    the same workspace must be refused."""
    mgr, _ = _manager(tmp_path, monkeypatch)
    mgr.submit("comp-a", "verify", "main", {})
    with pytest.raises(RunRefused, match="would rewrite the range under it"):
        mgr.submit("comp-a", "verify", "main", {})


def test_a_verify_is_refused_while_a_redeploy_is_in_flight(tmp_path, monkeypatch):
    """F-207: the mutual exclusion is across ALL range-writer actions, not just same-action."""
    mgr, _ = _manager(tmp_path, monkeypatch)
    mgr.submit("comp-a", "redeploy", "main", {"mode": "reset"})
    with pytest.raises(RunRefused, match="would rewrite the range under it"):
        mgr.submit("comp-a", "verify", "main", {})


def test_two_concurrent_verifies_one_wins_one_is_refused(tmp_path, monkeypatch):
    """F-207 (TOCTOU): two verify submits racing on the same workspace must not both
    queue. The _submit_lock serializes the final check with the insert so exactly one
    wins, even when both pass the early (pre-lock) guards simultaneously."""
    mgr, _ = _manager(tmp_path, monkeypatch)

    # Widen the race window: make the store read slow enough that both threads are inside
    # their early guards before either reaches the create.
    original_list = mgr.store.list_runs

    def slow_list(*args, **kwargs):
        import time
        time.sleep(0.05)
        return original_list(*args, **kwargs)

    monkeypatch.setattr(mgr.store, "list_runs", slow_list)

    results = []
    barrier = threading.Barrier(2)

    def try_submit():
        barrier.wait(timeout=10)
        try:
            rec = mgr.submit("comp-a", "verify", "main", {})
            results.append(("ok", rec["id"]))
        except RunRefused as e:
            results.append(("refused", str(e)))
        except Exception as e:
            results.append(("error", f"{type(e).__name__}: {e}"))

    threads = [threading.Thread(target=try_submit) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    ok = [r for r in results if r[0] == "ok"]
    refused = [r for r in results if r[0] == "refused"]
    errors = [r for r in results if r[0] == "error"]
    assert not errors, f"unexpected errors: {errors}"
    assert len(ok) == 1, f"expected exactly one success, got {results}"
    assert len(refused) == 1, f"expected exactly one refusal, got {results}"


# ── F-224: run ID collision retry ───────────────────────────────────────────────────────


def test_run_id_collision_retries_with_a_fresh_id(tmp_path, monkeypatch):
    """F-224: run IDs used only 32 bits of UUID4 (~78k runs for 50% collision probability).
    On a primary-key collision the store raises RunIdCollision and submit() retries with
    a fresh id instead of crashing with an unhandled IntegrityError."""
    mgr, _ = _manager(tmp_path, monkeypatch)

    real_uuid4 = uuid.uuid4
    calls = []

    def mock_uuid4():
        calls.append(1)
        if len(calls) <= 2:
            # First two calls return the SAME value → the second submit's first attempt
            # collides with the first submit's row.
            return uuid.UUID("12345678123456781234567812345678")
        return real_uuid4()

    monkeypatch.setattr(uuid, "uuid4", mock_uuid4)

    rec1 = mgr.submit("comp-a", "deploy", "main", {"teams": 1})
    assert rec1["id"] == "run-1234567812345678"

    # Second submit: first attempt generates the same id → RunIdCollision → retry with a
    # fresh uuid → succeeds with a different id.
    rec2 = mgr.submit("comp-a", "deploy", "main", {"teams": 1})
    assert rec2["id"] != rec1["id"]
    assert rec2["id"].startswith("run-")
    assert len(rec2["id"]) == len("run-") + 16  # 64 bits of hex, not 32


def test_run_ids_use_64_bits_of_uuid4(tmp_path, monkeypatch):
    """F-224: the id prefix is 16 hex chars (64 bits), not 8 (32 bits)."""
    mgr, _ = _manager(tmp_path, monkeypatch)
    rec = mgr.submit("comp-a", "deploy", "main", {"teams": 1})
    assert rec["id"].startswith("run-")
    assert len(rec["id"]) == len("run-") + 16


def test_store_create_run_raises_run_id_collision_on_duplicate(tmp_path):
    """F-224 (store.py half): create_run signals a primary-key collision with the
    specific RunIdCollision exception, not a raw sqlite3.IntegrityError."""
    store = Store(tmp_path / "db.sqlite3")
    run_dir = tmp_path / "run-x"
    run_dir.mkdir(parents=True)
    store.create_run("run-x", "comp-a", "deploy", "main", {}, run_dir, run_dir / "run.log")
    with pytest.raises(RunIdCollision):
        store.create_run("run-x", "comp-a", "deploy", "main", {}, run_dir,
                         run_dir / "run.log")

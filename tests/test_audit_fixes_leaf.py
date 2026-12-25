"""Regression tests for the 2026-12 audit findings fixed in the leaf modules.

One test group per finding: 226 (diagnose.redact short credentials), 225 (competition
engine poll cleartext http), 213 (config.default_engine_ref mutable `main`), 223
(retention.archive_run stale stored paths), and 218-221 (parser robustness: non-mapping
JSON/YAML must degrade cleanly, never AttributeError/TypeError).
"""

import json
from pathlib import Path

import pytest

from dashboard import competition, config, diagnose, evidence, inventory, nodes, retention
from dashboard.retention import archive_run
from dashboard.store import Store

@pytest.mark.parametrize("line,expected", [
    ("password=s3cr3t", "password=<redacted>"),
    ("token=abc123", "token=<redacted>"),
    ("Bearer xy12345", "Bearer <redacted>"),
    ("password=a", "password=<redacted>"),
    ("api_key=x", "api_key=<redacted>"),
    ("secret: z", "secret: <redacted>"),
])
def test_redact_catches_short_credentials(line, expected):
    assert diagnose.redact(line) == expected

def test_redact_still_catches_long_credentials():
    out = diagnose.redact("password=longenoughpassword token=abcdef1234567890")
    assert "longenoughpassword" not in out and "abcdef1234567890" not in out
    assert out.count("<redacted>") == 2

def test_redact_empty_value_does_not_crash():
    assert diagnose.redact("password=") == "password="
    assert diagnose.redact('password=""') == 'password=""'
    assert diagnose.redact("Bearer ") == "Bearer"

def test_redact_does_not_mangle_prose():
    for line in ("the password is correct",
                 "harmless: the password policy is short",
                 "note: token bucket empty"):
        assert diagnose.redact(line) == line

class _Resp:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload

class _RecordingSession:
    """A requests.Session stand-in that records every URL it is asked to hit."""

    def __init__(self, payload=None):
        self.calls = []
        self.payload = payload if payload is not None else {"competition_started": False}
        self.verify = True

    def __enter__(self): return self
    def __exit__(self, *exc): return False

    def post(self, url, json, timeout):
        self.calls.append(("POST", url, json))
        return _Resp(self.payload)

    def get(self, url, timeout):
        self.calls.append(("GET", url, None))
        return _Resp(self.payload)

def _engine_ws(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir(exist_ok=True)
    (ws / "estate-state.json").write_text(json.dumps(
        {"identity": {"comp_name": "c", "run_id": "run-e", "engine_mgmt_ip": "10.0.0.9"},
         "run": {}}))
    return ws

def _poll(monkeypatch, tmp_path, session):
    monkeypatch.setattr(competition.requests, "Session", lambda: session)
    return competition.engine_status(_engine_ws(tmp_path), {"scoring_password": "s3cr3t"})

def test_engine_poll_defaults_to_https_never_cleartext(tmp_path, monkeypatch):
    monkeypatch.delenv("TEZ_ENGINE_SCHEME", raising=False)
    monkeypatch.delenv("TEZ_ENGINE_ALLOW_HTTP", raising=False)
    session = _RecordingSession()
    assert _poll(monkeypatch, tmp_path, session) == {"competition_started": False}
    urls = [url for _, url, _ in session.calls]
    assert urls and all(u.startswith("https://10.0.0.9") for u in urls)
    post = next(c for c in session.calls if c[0] == "POST")
    assert post[2]["password"] == "s3cr3t"
    assert post[1].startswith("https://")

def test_engine_poll_refuses_http_scheme_without_the_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("TEZ_ENGINE_SCHEME", "http")
    monkeypatch.delenv("TEZ_ENGINE_ALLOW_HTTP", raising=False)
    session = _RecordingSession()
    _poll(monkeypatch, tmp_path, session)
    assert all(url.startswith("https://") for _, url, _ in session.calls)

def test_engine_poll_http_only_with_the_explicit_opt_in(tmp_path, monkeypatch):
    monkeypatch.delenv("TEZ_ENGINE_SCHEME", raising=False)
    monkeypatch.setenv("TEZ_ENGINE_ALLOW_HTTP", "1")
    session = _RecordingSession()
    assert _poll(monkeypatch, tmp_path, session) == {"competition_started": False}
    assert all(url.startswith("http://10.0.0.9") for _, url, _ in session.calls)

def test_engine_poll_tls_verification_defaults_on_with_scoped_opt_out(tmp_path, monkeypatch):
    monkeypatch.delenv("TEZ_ENGINE_TLS_VERIFY", raising=False)
    session = _RecordingSession()
    _poll(monkeypatch, tmp_path, session)
    assert session.verify is True

    monkeypatch.setenv("TEZ_ENGINE_TLS_VERIFY", "0")
    session = _RecordingSession()
    _poll(monkeypatch, tmp_path, session)
    assert session.verify is False

def test_the_global_insecure_warning_suppression_is_gone():
    import urllib3
    import warnings
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warnings.warn("probe", urllib3.exceptions.InsecureRequestWarning)
    assert any(issubclass(w.category, urllib3.exceptions.InsecureRequestWarning)
               for w in caught)

def test_default_engine_ref_is_pinned_not_main(monkeypatch):
    monkeypatch.delenv("TEZ_ENGINE_REF", raising=False)
    ref = config.default_engine_ref()
    assert ref == config.DEFAULT_ENGINE_REF
    assert ref != "main"
    assert ref == "estate-v0.3.0"

def test_default_engine_ref_honors_the_environment(monkeypatch):
    monkeypatch.setenv("TEZ_ENGINE_REF", "0" * 40)
    assert config.default_engine_ref() == "0" * 40
    monkeypatch.setenv("TEZ_ENGINE_REF", "v0.2.0")
    assert config.default_engine_ref() == "v0.2.0"

def _archivable_run(tmp_path, run_id="run-a"):
    data = tmp_path / "data"
    run_dir = data / "runs" / run_id
    ws = run_dir / "comp"
    ws.mkdir(parents=True)
    (ws / "Compfile").write_text("name c\n")
    (ws / "estate-state.json").write_text(json.dumps({
        "identity": {"comp_name": "c", "run_id": run_id}, "resources": []}))
    log = run_dir / "run.log"
    log.write_text("phase 8/8 done\n")
    store = Store(data / "dashboard.sqlite3")
    store.create_run(run_id, "c", "deploy", "estate-v0.3.0",
                     {"comp_dir": str(ws)}, run_dir, log)
    store.update_run(run_id, state="succeeded", returncode=0)
    return data, store, run_dir, ws, log

def test_archive_run_rewrites_the_stored_paths(tmp_path):
    data, store, run_dir, ws, log = _archivable_run(tmp_path)
    store.retire_range(str(ws), "c", "test retire")

    moved = archive_run(store, "run-a", data_dir=data, day="2026-12-11")
    dest = Path(moved["to"])

    row = store.get_run("run-a")
    assert row["run_dir"] == str(dest)
    assert row["log_path"] == str(dest / "run.log")
    assert Path(row["log_path"]).is_file()
    assert row["params"]["comp_dir"] == str(dest / "comp")
    assert not run_dir.exists()

    retires = store.list_range_retires()
    assert str(dest / "comp") in retires
    assert str(ws) not in retires
    from dashboard import ranges
    rng = next(r for r in ranges.build_ranges(store) if r["comp_id"] == "c")
    assert rng["state"] == "retired" and rng["workspace_missing"] is False
    assert rng["key"] == str((dest / "comp").resolve())

def test_archive_run_still_refuses_a_non_retired_range(tmp_path):
    data, store, run_dir, ws, log = _archivable_run(tmp_path)
    with pytest.raises(retention.RetentionRefused, match="not retired"):
        archive_run(store, "run-a", data_dir=data, day="2026-12-11")
    assert store.get_run("run-a")["run_dir"] == str(run_dir)
    assert run_dir.is_dir()

@pytest.fixture
def nodes_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    return tmp_path

def _write_catalog(tmp_path, text):
    (tmp_path / "nodes.json").write_text(text)

@pytest.mark.parametrize("text", [
    "[1, 2, 3]",
    "42",
    '"just a string"',
    '{"nodes": "string"}',
    '{"nodes": [1, 2]}',
    '{"nodes": [], "balancing": []}',
])
def test_nodes_load_rejects_malformed_shapes(nodes_data_dir, text):
    _write_catalog(nodes_data_dir, text)
    with pytest.raises(ValueError, match="node catalog is malformed"):
        nodes.load()

def test_nodes_load_still_accepts_a_valid_catalog(nodes_data_dir):
    _write_catalog(nodes_data_dir, json.dumps(
        {"balancing": {"mode": "round-robin"},
         "nodes": [{"name": "node-a", "platform": "proxmox", "endpoint": "https://x:8006",
                    "node": "pve1", "datastore": "store-a", "token": "t"}]}))
    catalog = nodes.load()
    assert catalog["nodes"][0]["name"] == "node-a"
    assert catalog["balancing"] == {"mode": "round-robin"}
    (nodes_data_dir / "nodes.json").unlink()
    assert nodes.load() == {"balancing": {}, "nodes": []}

@pytest.mark.parametrize("text", [
    "- a\n- b\n",
    "[1, 2]",
    "42",
    "just a string",
    "- deploy:\n    red_vmid: 5\n",
])
def test_yaml_config_that_is_not_a_mapping_degrades_to_empty(tmp_path, text):
    path = tmp_path / ".badauto-config.yaml"
    path.write_text(text)
    assert inventory._yaml(path) == {}

def test_yaml_config_mapping_still_reads(tmp_path):
    path = tmp_path / ".badauto-config.yaml"
    path.write_text("deploy:\n  red_vmid: 5\n  red_ip: 10.1.0.5\n")
    assert inventory._yaml(path) == {"deploy": {"red_vmid": 5, "red_ip": "10.1.0.5"}}
    assert inventory._yaml(tmp_path / "missing.yaml") == {}

def test_red01_survives_a_list_shaped_badauto_config(tmp_path):
    """The finding's crash path: cfg.get("deploy") on a list-shaped config."""
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / ".badauto-config.yaml").write_text("- a\n- b\n")
    assert inventory._red01(ws, {}, {}) is None

@pytest.mark.parametrize("document", [
    {"teardown": {"done": 5}},
    {"teardown": {"done": "red01"}},
    {"teardown": {"done": 3.5}},
    {"teardown": "not-a-mapping"},
    ["top-level", "list"],
    "just a string",
])
def test_teardown_degrades_malformed_sections(document):
    out = inventory._teardown(document)
    assert out == {"run_id": None, "done": [], "red01_done": False}

def test_teardown_still_reads_a_valid_journal():
    out = inventory._teardown({"teardown": {"run_id": "run-d", "done": ["red01", "engine"]}})
    assert out == {"run_id": "run-d", "done": ["red01", "engine"], "red01_done": True}
    out = inventory._teardown({"teardown": {"run_id": "run-d", "done": {"red01": {"at": 1}}}})
    assert out["done"] == ["red01"] and out["red01_done"] is True

def _evidence_set(tmp_path, text, name="set-one"):
    root = tmp_path / "run-x" / "evidence" / name
    root.mkdir(parents=True)
    (root / "test.json").write_text(text)
    return root

@pytest.mark.parametrize("text", [
    "[1, 2, 3]",
    "42",
    '"just a string"',
    '{"verdict": "GREEN"}',
])
def test_read_degrades_malformed_test_json(tmp_path, text):
    path = _evidence_set(tmp_path, text)
    found = evidence._read(path)
    if found is not None:
        assert found["verdict"] is None
    assert evidence.latest_verdict(tmp_path / "run-x") is None

def test_read_degrades_a_non_mapping_created_by_without_losing_the_verdict(tmp_path):
    path = _evidence_set(tmp_path, json.dumps(
        {"verdict": {"status": "GREEN"}, "created_by": "x"}))
    found = evidence._read(path)
    assert found["verdict"] == "GREEN"
    assert found["worktree"] is None and found["launched_by"] is None

def test_read_still_reads_a_valid_test_json(tmp_path):
    path = _evidence_set(tmp_path, json.dumps({
        "verdict": {"status": "GREEN", "score": 42, "gates_passed": 3},
        "created_by": {"worktree": "/data/runs/run-x/comp"},
        "run_id": "engine-run-1", "kind": "scrim", "created_at": 1700000000.0}))
    found = evidence._read(path)
    assert found["verdict"] == "GREEN"
    assert found["score"] == 42
    assert found["gates"] == {"pass": 3}
    assert found["launched_by"] == "run-x"
    assert evidence.latest_verdict(tmp_path / "run-x")["verdict"] == "GREEN"

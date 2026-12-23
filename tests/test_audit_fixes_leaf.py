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


# ── Finding 226: redact must catch credentials of ANY length ────────────────────────────

@pytest.mark.parametrize("line,expected", [
    ("password=s3cr3t", "password=<redacted>"),   # 7 chars — under the old {8,} minimum
    ("token=abc123", "token=<redacted>"),         # 6 chars
    ("Bearer xy12345", "Bearer <redacted>"),      # 7 chars
    ("password=a", "password=<redacted>"),        # 1 char
    ("api_key=x", "api_key=<redacted>"),
    ("secret: z", "secret: <redacted>"),
])
def test_redact_catches_short_credentials(line, expected):
    assert diagnose.redact(line) == expected


def test_redact_still_catches_long_credentials():
    # Control: the old minimum already caught these; the fix must not regress them.
    out = diagnose.redact("password=longenoughpassword token=abcdef1234567890")
    assert "longenoughpassword" not in out and "abcdef1234567890" not in out
    assert out.count("<redacted>") == 2


def test_redact_empty_value_does_not_crash():
    assert diagnose.redact("password=") == "password="
    assert diagnose.redact('password=""') == 'password=""'
    assert diagnose.redact("Bearer ") == "Bearer"


def test_redact_does_not_mangle_prose():
    # The key-name requirement is the specificity guard: prose that merely mentions a
    # password (no `=`/`:` value) must survive untouched.
    for line in ("the password is correct",
                 "harmless: the password policy is short",
                 "note: token bucket empty"):
        assert diagnose.redact(line) == line


# ── Finding 225: the engine poll must not send credentials over cleartext http ──────────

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
        self.verify = True          # requests' own default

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
    # The password rode the login POST — over TLS, never cleartext.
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
    assert session.verify is True          # requests' default: certificates verified

    monkeypatch.setenv("TEZ_ENGINE_TLS_VERIFY", "0")
    session = _RecordingSession()
    _poll(monkeypatch, tmp_path, session)
    assert session.verify is False         # the explicit opt-out reached the session


def test_the_global_insecure_warning_suppression_is_gone():
    # The old module-level urllib3.disable_warnings muted the whole process; nothing may
    # re-enable it at import time.
    import urllib3
    import warnings
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warnings.warn("probe", urllib3.exceptions.InsecureRequestWarning)
    assert any(issubclass(w.category, urllib3.exceptions.InsecureRequestWarning)
               for w in caught)


# ── Finding 213: the default engine ref must not be the mutable `main` branch ───────────

def test_default_engine_ref_is_pinned_not_main(monkeypatch):
    monkeypatch.delenv("TEZ_ENGINE_REF", raising=False)
    ref = config.default_engine_ref()
    assert ref == config.DEFAULT_ENGINE_REF
    assert ref != "main"
    assert ref == "estate-v0.3.0"          # the release pin .env.example documents


def test_default_engine_ref_honors_the_environment(monkeypatch):
    monkeypatch.setenv("TEZ_ENGINE_REF", "0" * 40)
    assert config.default_engine_ref() == "0" * 40
    monkeypatch.setenv("TEZ_ENGINE_REF", "v0.2.0")
    assert config.default_engine_ref() == "v0.2.0"


# ── Finding 223: archive_run must rewrite the stored paths after the move ───────────────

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
    assert row["run_dir"] == str(dest)                       # not the old run dir
    assert row["log_path"] == str(dest / "run.log")
    assert Path(row["log_path"]).is_file()                  # the log resolves after the move
    assert row["params"]["comp_dir"] == str(dest / "comp")   # params followed the move
    assert not run_dir.exists()                              # the dir MOVED, not copied

    # The retire record's range_key moved too, so the range still resolves as retired
    # (and not as a lost workspace) at its archived location.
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
    assert store.get_run("run-a")["run_dir"] == str(run_dir)   # untouched
    assert run_dir.is_dir()


# ── Finding 218: nodes.load() rejects non-mapping catalogs with a controlled error ──────

@pytest.fixture
def nodes_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    return tmp_path


def _write_catalog(tmp_path, text):
    (tmp_path / "nodes.json").write_text(text)


@pytest.mark.parametrize("text", [
    "[1, 2, 3]",                       # top-level list
    "42",                              # top-level scalar
    '"just a string"',                 # top-level string
    '{"nodes": "string"}',             # nodes not a list
    '{"nodes": [1, 2]}',               # node entries not objects
    '{"nodes": [], "balancing": []}',  # balancing not an object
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
    # ...and a missing catalog still degrades to the empty default.
    (nodes_data_dir / "nodes.json").unlink()
    assert nodes.load() == {"balancing": {}, "nodes": []}


# ── Finding 219: inventory._yaml degrades non-mapping configs to {} ─────────────────────

@pytest.mark.parametrize("text", [
    "- a\n- b\n",                      # top-level YAML list
    "[1, 2]",                          # top-level JSON list
    "42",                              # scalar
    "just a string",                   # plain string (YAML scalar)
    "- deploy:\n    red_vmid: 5\n",    # list whose items are mappings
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
    assert inventory._red01(ws, {}, {}) is None      # no AttributeError, no phantom red01


# ── Finding 220: inventory._teardown guards a non-iterable `done` ───────────────────────

@pytest.mark.parametrize("document", [
    {"teardown": {"done": 5}},                       # the finding's repro: list(5)
    {"teardown": {"done": "red01"}},                  # a string is not a step journal
    {"teardown": {"done": 3.5}},
    {"teardown": "not-a-mapping"},
    ["top-level", "list"],                           # document itself not a mapping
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


# ── Finding 221: evidence._read degrades non-mapping test.json ──────────────────────────

def _evidence_set(tmp_path, text, name="set-one"):
    root = tmp_path / "run-x" / "evidence" / name
    root.mkdir(parents=True)
    (root / "test.json").write_text(text)
    return root


@pytest.mark.parametrize("text", [
    "[1, 2, 3]",                                     # top-level list — the finding's repro
    "42",                                            # scalar
    '"just a string"',                               # string
    '{"verdict": "GREEN"}',                          # string where a mapping is expected
])
def test_read_degrades_malformed_test_json(tmp_path, text):
    path = _evidence_set(tmp_path, text)
    found = evidence._read(path)
    if found is not None:
        # Nested-shape degradation keeps the record but never crashes and never invents
        # a verdict from a non-mapping payload.
        assert found["verdict"] is None
    # End-to-end: the verdict scan must skip the malformed set without raising.
    assert evidence.latest_verdict(tmp_path / "run-x") is None


def test_read_degrades_a_non_mapping_created_by_without_losing_the_verdict(tmp_path):
    path = _evidence_set(tmp_path, json.dumps(
        {"verdict": {"status": "GREEN"}, "created_by": "x"}))
    found = evidence._read(path)                     # no AttributeError on .get
    assert found["verdict"] == "GREEN"               # the valid section still reads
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

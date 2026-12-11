"""Regression tests for the 2026-12-11 dashboard security-assessment fixes.

F-066 fail-closed auth, F-067 attribution/ref validation, F-071 retire liveness, F-072
TLS config + node-health surfacing. The module-level path/containment and node-catalog
fixes live beside their own suites (test_comps_api, test_nodes_catalog, test_comps_routes).
"""

import json
import logging
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dashboard import config, nodes
from dashboard.runner import RunManager
from dashboard.store import Store


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """An empty data dir and NO tokens/dev flag: the fail-closed default of F-066."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    monkeypatch.delenv("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED", raising=False)
    monkeypatch.delenv("TEZ_DASHBOARD_TOKENS", raising=False)
    nodes._health.clear()
    return tmp_path


def _app():
    from dashboard.app import create_app
    return create_app()


# ── F-066: auth fails closed ───────────────────────────────────────────────────────────

def test_an_empty_token_set_refuses_to_start():
    with pytest.raises(RuntimeError, match="TEZ_DASHBOARD_TOKENS"):
        _app()


def test_malformed_token_pairs_are_a_startup_error(monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED", "1")
    for bad in ("broken", "name=", "=token", "a=x,b"):
        monkeypatch.setenv("TEZ_DASHBOARD_TOKENS", bad)
        with pytest.raises(ValueError, match="malformed"):
            _app()


def test_the_dev_flag_explicitly_allows_an_unauthenticated_instance(monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED", "1")
    http = TestClient(_app())
    assert http.get("/api/health").status_code == 200
    assert http.get("/api/runs").status_code == 200


def test_configured_tokens_gate_the_api_and_leave_health_open(monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_TOKENS", "lead=sekrit,worker=other")
    http = TestClient(_app())
    assert http.get("/api/health").status_code == 200
    assert http.get("/api/runs").status_code == 401
    assert http.get("/api/runs",
                    headers={"Authorization": "Bearer sekrit"}).status_code == 200
    assert http.get("/api/runs",
                    headers={"Authorization": "Bearer nope"}).status_code == 401


# ── F-067: attributed runs + validated engine ref ──────────────────────────────────────

@pytest.fixture()
def submit_app(monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_TOKENS", "lead=sekrit")
    captured = {}

    def fake_submit(self, comp_id, action, engine_ref, params):
        captured.update(comp_id=comp_id, action=action, engine_ref=engine_ref, params=dict(params))
        return {"id": "run-x", "params": params}

    monkeypatch.setattr(RunManager, "submit", fake_submit)
    return TestClient(_app()), captured


def _submit(http, **body):
    body.setdefault("comp_id", "c")
    body.setdefault("action", "deploy")
    return http.post("/api/runs", headers={"Authorization": "Bearer sekrit"}, json=body)


def test_a_submitted_run_records_the_authenticated_client(submit_app):
    http, captured = submit_app
    # a caller-supplied params.submitted_by must not override the authenticated name
    assert _submit(http, params={"submitted_by": "spoofed"}).status_code == 200
    assert captured["params"]["submitted_by"] == "lead"


def test_successful_auth_is_logged_with_the_client_name(submit_app, caplog):
    http, _ = submit_app
    with caplog.at_level(logging.INFO, logger="dashboard.auth"):
        assert http.get("/api/runs",
                        headers={"Authorization": "Bearer sekrit"}).status_code == 200
    assert any("authorized" in rec.message and "lead" in rec.message for rec in caplog.records)


def test_a_shell_shaped_engine_ref_never_reaches_the_runner(submit_app):
    http, captured = submit_app
    for bad in ("-main", "../main", "main;rm -rf /", "main ref", "main~1", "a//b",
                "main.lock", "main.", "a@{b}", "main^"):
        assert _submit(http, engine_ref=bad).status_code == 400, bad
        assert captured == {}, bad
    ok = _submit(http, engine_ref="fix/branch-1.2")
    assert ok.status_code == 200, ok.text
    assert captured["engine_ref"] == "fix/branch-1.2"
    # an empty ref keeps meaning "the service's pinned default"
    assert _submit(http, engine_ref="").status_code == 200


# ── F-071: retire needs a liveness proof ───────────────────────────────────────────────

@pytest.fixture()
def live_range(monkeypatch):
    from dashboard.app import create_app
    data = config.data_dir()
    ws = data / "runs" / "run-live" / "comp"
    ws.mkdir(parents=True)
    (ws / "Compfile").write_text("name live\n")
    (ws / "estate-state.json").write_text(json.dumps({
        "identity": {"comp_name": "live", "run_id": "run-live"},
        "run": {"last_phase": 8, "seeded": True},
        "resources": [{"kind": "team_box", "name": "box1", "vmid": 101}]}))
    store = Store(data / "dashboard.sqlite3")
    store.create_run("run-live", "live", "deploy", "main", {}, ws.parent, ws.parent / "run.log")
    store.update_run("run-live", state="succeeded", returncode=0)
    monkeypatch.setenv("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED", "1")
    return TestClient(create_app()), ws


def test_retiring_a_live_range_without_force_is_refused(live_range):
    http, ws = live_range
    r = http.post("/api/ranges/retire", json={"range": str(ws)})
    assert r.status_code == 409
    assert "live infrastructure" in r.json()["detail"]
    row = http.get("/api/ranges").json()[0]
    assert row["state"] == "live" and row["live"] is True


def test_a_forced_retire_is_logged_and_shows_the_conflict(live_range, caplog):
    http, ws = live_range
    with caplog.at_level(logging.WARNING, logger="dashboard.app"):
        r = http.post("/api/ranges/retire",
                      json={"range": str(ws), "by": "operator", "force": True})
    assert r.status_code == 200, r.text
    assert r.json()["retired_but_live"] is True
    row = http.get("/api/ranges").json()[0]
    assert row["state"] == "retired"
    assert row["retired_but_live"] is True  # not silently retired: the VMs still record
    assert any("force" in rec.message for rec in caplog.records)


def test_retiring_a_range_with_nothing_recorded_needs_no_force(monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED", "1")
    data = config.data_dir()
    ws = data / "runs" / "run-gone" / "comp"
    ws.mkdir(parents=True)
    (ws / "Compfile").write_text("name gone\n")
    (ws / "estate-state.json").write_text(json.dumps(
        {"identity": {"comp_name": "gone", "run_id": "run-gone"}, "resources": []}))
    store = Store(data / "dashboard.sqlite3")
    store.create_run("run-gone", "gone", "deploy", "main", {}, ws.parent, ws.parent / "run.log")
    store.update_run("run-gone", state="succeeded", returncode=0)
    from dashboard.app import create_app
    http = TestClient(create_app())
    r = http.post("/api/ranges/retire", json={"range": str(ws)})
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "retired"
    assert r.json()["retired_but_live"] is False


# ── F-072: transport config + node health surface ─────────────────────────────────────

def test_tls_is_off_unless_both_files_are_configured(monkeypatch):
    monkeypatch.delenv("TEZ_DASHBOARD_TLS_CERT", raising=False)
    monkeypatch.delenv("TEZ_DASHBOARD_TLS_KEY", raising=False)
    assert config.tls_files() is None
    monkeypatch.setenv("TEZ_DASHBOARD_TLS_CERT", "/etc/ssl/dashboard.crt")
    with pytest.raises(ValueError, match="both"):
        config.tls_files()
    monkeypatch.setenv("TEZ_DASHBOARD_TLS_KEY", "/etc/ssl/dashboard.key")
    assert config.tls_files() == {"ssl_certfile": "/etc/ssl/dashboard.crt",
                                  "ssl_keyfile": "/etc/ssl/dashboard.key"}


def test_health_surfaces_the_recorded_node_probe(monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_TOKENS", "lead=sekrit")
    now = time.time()
    nodes._health.update({"node-a": {"ok": False, "checked_at": now, "last_ok": now - 60,
                                     "last_error": "URLError: unreachable"}})
    body = TestClient(_app()).get("/api/health").json()
    assert body["nodes"]["node-a"]["last_error"] == "URLError: unreachable"
    assert body["nodes"]["node-a"]["last_ok"] == now - 60

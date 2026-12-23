"""Regression tests for the 2026-12 audit web findings (61, 209, 60, 53, 205, 67, 217).

Each test pins one finding; the finding number is named in the test. Offline: the app is
built against a tmp data dir, the engine/nakon checkouts are mocked where a route needs
them, and the student-portal tunnel always refuses.
"""

import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import estate, student_portal
from dashboard.runner import RunManager
from dashboard.store import Store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """The full app with two labeled tokens; server exceptions surface as status codes."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("TEZ_DASHBOARD_TOKENS", "zcode=sekrit,hn=other")
    monkeypatch.setattr(RunManager, "ensure_repos", lambda self: None)
    monkeypatch.setattr(RunManager, "refresh_comps", lambda self: None)
    monkeypatch.setattr(RunManager, "_run", lambda self, *a, **k: None)
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


def _ops_token(tmp_path):
    """A per-range ops token, minted the way a deploy submit mints it."""
    store = Store(tmp_path / "data" / "dashboard.sqlite3")
    return store.mint_range_token("/data/runs/run-deploy/comp", "comp-a")


# ── F-61: /docs, /redoc, /openapi.json served the private API schema anonymously ────────

def test_schema_routes_are_not_served(client):
    # The docs routes are disabled on BOTH FastAPI constructors (comps_api's router —
    # docs included — is extended into the main app), and the SPA fallback 404s these
    # paths instead of soft-200ing the index.html.
    for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert client.get(path).status_code == 404, path
        assert client.get(path, headers={"Authorization": "Bearer sekrit"}).status_code == 404, path


# ── F-209: bare tokens (no Bearer scheme) were accepted ─────────────────────────────────

def test_bearer_scheme_is_required(client):
    url = "/api/runs"
    assert client.get(url, headers={"Authorization": "sekrit"}).status_code == 401      # bare
    assert client.get(url, headers={"Authorization": "Basic sekrit"}).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer"}).status_code == 401       # no credential
    assert client.get(url, headers={"Authorization": "Bearer sekrit"}).status_code == 200
    # the scheme is case-insensitive per RFC 7235
    assert client.get(url, headers={"Authorization": "bearer sekrit"}).status_code == 200
    assert client.get(url, headers={"Authorization": "BEARER sekrit"}).status_code == 200
    # a wrong token still fails either way
    assert client.get(url, headers={"Authorization": "Bearer nope"}).status_code == 401


def test_ops_token_requires_the_bearer_scheme(client, tmp_path):
    token = _ops_token(tmp_path)
    url = "/api/ops/requests"
    assert client.post(url, json={"requests": []},
                       headers={"Authorization": token}).status_code == 401          # bare
    assert client.post(url, json={"requests": []},
                       headers={"Authorization": f"Basic {token}"}).status_code == 401
    r = client.post(url, json={"requests": []}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json() == {"statuses": {}}


# ── F-60: the ops body was fully parsed before the token check ──────────────────────────

def test_ops_token_is_checked_before_the_body_is_parsed(client, tmp_path):
    url = "/api/ops/requests"
    big = b"x" * 70000  # > 64 KiB and not JSON
    # Unauthenticated: the token check runs first, so the body is never decoded — a 401,
    # not the 422 a body-parse error used to produce before the auth check ran.
    assert client.post(url, content=big,
                       headers={"content-type": "application/json"}).status_code == 401
    assert client.post(url, json={"requests": []}).status_code == 401
    # Authenticated: the body is read now — capped at 64 KiB, and parse errors still 422.
    auth = {"Authorization": f"Bearer {_ops_token(tmp_path)}",
            "content-type": "application/json"}
    assert client.post(url, content=big, headers=auth).status_code == 413
    assert client.post(url, content=b"not json", headers=auth).status_code == 422
    r = client.post(url, json={"requests": [{"id": 1, "team": "team1", "box": "web01"}]},
                    headers={"Authorization": f"Bearer {_ops_token(tmp_path)}"})
    assert r.status_code == 200 and r.json()["statuses"] == {"1": "pending"}


# ── F-53: /api/catalog 500'd while /api/catalog/{name} 503'd on missing engine modules ──

def test_catalog_routes_agree_on_503_when_engine_constants_cannot_import(client, monkeypatch):
    from dashboard import comps_api
    rows = [{"id": 1, "name": "x", "description": "fake row", "platform": "linux",
             "category": "service", "type": "service", "run_as": "root",
             "depends_on": [], "required_vars": []}]
    # The catalog source still answers; only the engine checkout's constants are gone.
    monkeypatch.setattr(comps_api, "catalog_rows", lambda refresh=False: rows)
    monkeypatch.setitem(sys.modules, "common", None)
    monkeypatch.setitem(sys.modules, "common.constants", None)
    auth = {"Authorization": "Bearer sekrit"}
    r_list = client.get("/api/catalog", headers=auth)
    r_entry = client.get("/api/catalog/x", headers=auth)
    assert r_list.status_code == 503, r_list.text
    assert r_entry.status_code == 503, r_entry.text


# ── F-217: the REST run-log route returned unredacted log text ──────────────────────────

def test_run_log_route_redacts_credentials(client, tmp_path):
    store = Store(tmp_path / "data" / "dashboard.sqlite3")
    run_dir = tmp_path / "data" / "runs" / "run-x"
    run_dir.mkdir(parents=True)
    log = run_dir / "run.log"
    log.write_text("step 1 ok\n"
                   "driver: password=s3cr3t connecting\n"
                   "token=abcdefgh12345 exported\n")
    store.create_run("run-x", "comp-a", "deploy", "main", {}, run_dir, log)
    store.update_run("run-x", state="failed", returncode=1)
    auth = {"Authorization": "Bearer sekrit"}
    r = client.get("/api/runs/run-x/log", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert "s3cr3t" not in body["text"]
    assert "abcdefgh12345" not in body["text"]
    assert "<redacted>" in body["text"]
    assert "step 1 ok" in body["text"]                       # non-secret lines survive
    assert body["offset"] == log.stat().st_size             # offset stays the RAW byte count
    assert body["running"] is False and body["returncode"] == 1
    assert client.get("/api/runs/run-x/log").status_code == 401  # still authenticated


# ── F-205 / F-67: student portal ────────────────────────────────────────────────────────

def _portal(tmp_path, monkeypatch, state, range_state):
    """A registered portal with one publication row; build_ranges/estate are stubbed."""
    store = Store(tmp_path / "db.sqlite3")
    private = FastAPI()
    student_portal.register(private, store)
    range_key = str((tmp_path / "one").resolve())
    row = store.publish_student_range("comp-a", range_key, "run-a", "a" * 32, "Spring")
    monkeypatch.setattr(estate, "load_flat", lambda _key: state)
    rng = {"id": "range-1", "key": range_key, "comp_id": "comp-a",
           "state": range_state, "runs": []}
    monkeypatch.setattr(student_portal, "build_ranges", lambda s: [rng])

    async def _no_tunnel(self, origin):
        raise OSError("no tunnel in tests")
    monkeypatch.setattr(student_portal.PortalTunnel, "url", _no_tunnel)
    return private, row


_PORTAL_UP = {"portal_up": True, "run_id": "run-a", "portal_student_secret": "origin-key",
              "portal_origin": {k: "test" for k in ("host", "user", "key_path", "known_hosts")}}


def test_proxy_post_without_origin_is_refused(tmp_path, monkeypatch):
    # F-205: a missing Origin used to count as same-origin, so a state-changing POST with
    # no Origin header (and no CSRF token) was accepted by the proxy.
    private, row = _portal(tmp_path, monkeypatch, _PORTAL_UP, "live")
    url = f"/event/{row['id']}/api/requests"
    with TestClient(private.state.student_app, base_url="https://student.example") as c:
        assert c.post(url, json={}).status_code == 403                                    # no Origin
        assert c.post(url, json={},
                      headers={"Origin": "https://evil.example"}).status_code == 403      # cross-origin
        assert c.post(url, json={},
                      headers={"Origin": "http://student.example"}).status_code == 403   # wrong scheme
        # a matching Origin passes the check (the stubbed tunnel then fails: 502, not 403)
        r = c.post(url, json={}, headers={"Origin": "https://student.example"})
        assert r.status_code != 403


def test_publication_reports_unpublished_when_the_portal_is_down(tmp_path, monkeypatch):
    # F-67: the publication row outlives its portal — the range went down after publishing.
    private, row = _portal(tmp_path, monkeypatch, {"run_id": "run-a"}, "down")
    c = TestClient(private, raise_server_exceptions=False)
    r = c.get("/api/ranges/range-1/student-portal")
    assert r.status_code == 200
    view = r.json()
    assert view["available"] is False
    assert view["published"] is False   # was: true, derived from the row alone
    assert view["url"] == ""
    # re-asserting published on a dead portal must 409, not early-return the stale view
    assert c.put("/api/ranges/range-1/student-portal",
                 json={"published": True}).status_code == 409


def test_publication_view_still_reports_published_when_the_portal_is_up(tmp_path, monkeypatch):
    # Control for F-67: row + availability => published stays true, and the early return
    # in set_publication still answers 200 for a live, already-published range.
    private, row = _portal(tmp_path, monkeypatch, _PORTAL_UP, "live")
    c = TestClient(private, raise_server_exceptions=False)
    view = c.get("/api/ranges/range-1/student-portal").json()
    assert view["available"] is True
    assert view["published"] is True
    assert view["url"].endswith(f"/event/{row['id']}/")
    r = c.put("/api/ranges/range-1/student-portal", json={"published": True})
    assert r.status_code == 200 and r.json()["published"] is True

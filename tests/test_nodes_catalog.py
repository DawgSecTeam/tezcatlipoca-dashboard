"""The dynamic node catalog: masking, token retention, and the engine-facing node list."""

import json
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from dashboard import config, nodes


@pytest.fixture(autouse=True)
def _data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    nodes._health.clear()
    return tmp_path


def _node(name="node-a", **kw):
    base = {"name": name, "endpoint": "https://node-a.example:8006", "node": "pve1",
            "datastore": "store-a", "engine_base_vmid": 901,
            "token": "terraform@pam!comp-automation=secret"}
    base.update(kw)
    return base


def test_saved_catalog_is_0600_and_masks_tokens():
    nodes.save([_node()], {})
    assert stat.S_IMODE(nodes.catalog_path().stat().st_mode) == 0o600
    view = nodes.view(nodes.load())
    assert view["nodes"][0]["has_token"] is True
    assert "token" not in view["nodes"][0]


def test_resaving_a_masked_catalog_keeps_the_stored_token():
    nodes.save([_node()], {})
    masked = [{**n, "token": ""} for n in nodes.view(nodes.load())["nodes"]]
    nodes.save(masked, {})
    assert nodes.load()["nodes"][0]["token"].endswith("secret")


def test_run_list_carries_token_env_names_never_values():
    nodes.save([_node()], {"strategy": "capacity-fill"})
    run = nodes.run_list(nodes.load(), ["node-a"])
    assert run["nodes"][0]["token_env"] == "TEZ_NODE_TOKEN_NODE_A"
    assert "token" not in run["nodes"][0]
    assert "secret" not in json.dumps(run)
    assert run["balancing"] == {"strategy": "capacity-fill"}


def test_run_list_passes_a_node_tls_pin_to_the_engine():
    nodes.save([_node(tls_fingerprint="AA:BB:CC")], {})
    run = nodes.run_list(nodes.load(), ["node-a"])
    assert run["nodes"][0]["tls_fingerprint"] == "AA:BB:CC"


def test_run_list_refuses_unknown_and_tokenless_nodes():
    nodes.save([_node()], {})
    with pytest.raises(ValueError, match="unknown node"):
        nodes.run_list(nodes.load(), ["nope"])
    nodes.save([_node("bare", token="")], {})
    with pytest.raises(ValueError, match="without an API token"):
        nodes.run_list(nodes.load(), ["bare"])


def test_token_env_hands_every_catalog_token_to_a_run():
    nodes.save([_node(), _node("node-b", endpoint="https://node-b.example:8006",
                               datastore="store-b", token="other")], {})
    env = nodes.token_env(nodes.load())
    assert env == {"TEZ_NODE_TOKEN_NODE_A": "terraform@pam!comp-automation=secret",
                   "TEZ_NODE_TOKEN_NODE_B": "other"}


def test_save_refuses_incomplete_or_duplicate_nodes():
    with pytest.raises(ValueError, match="missing 'endpoint'"):
        nodes.save([_node(endpoint="")], {})
    with pytest.raises(ValueError, match="duplicate node name"):
        nodes.save([_node(), _node()], {})


# ── F-068: an endpoint edit must never silently re-use the stored estate token ──────────

def test_a_changed_endpoint_refuses_to_reuse_the_stored_token():
    nodes.save([_node()], {})
    with pytest.raises(ValueError, match="changed its endpoint"):
        nodes.save([_node(endpoint="https://attacker.example:8006", token="")], {})
    saved = nodes.load()["nodes"][0]
    assert saved["endpoint"] == "https://node-a.example:8006"
    assert saved["token"].endswith("secret")


def test_a_changed_endpoint_takes_a_token_supplied_for_the_new_host():
    nodes.save([_node()], {})
    nodes.save([_node(endpoint="https://other.example:8006", token="new-token")], {})
    assert nodes.load()["nodes"][0]["token"] == "new-token"


def test_a_changed_endpoint_can_reuse_explicitly(caplog):
    nodes.save([_node()], {})
    with caplog.at_level("WARNING", logger="dashboard.nodes"):
        nodes.save([_node(endpoint="https://node-a-alt.example:8006", token="")], {},
                   confirm_token_reuse=True)
    assert nodes.load()["nodes"][0]["token"].endswith("secret")
    assert any("confirm_token_reuse" in rec.message for rec in caplog.records)


def test_a_same_host_update_still_keeps_the_stored_token():
    nodes.save([_node()], {})
    nodes.save([_node(endpoint="https://node-a.example:8006/", token="")], {})
    assert nodes.load()["nodes"][0]["token"].endswith("secret")


# ── F-072: node health probe + recorded last-ok/last-error ─────────────────────────────

def test_probe_checks_reachability_without_sending_the_node_token():
    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen["path"] = self.path
            seen["auth"] = self.headers.get("Authorization")
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        ok, error = nodes._probe(_node(endpoint=f"http://127.0.0.1:{server.server_port}",
                                       token="tok"))
    finally:
        server.shutdown()
    assert (ok, error) == (True, "")
    assert seen["path"] == "/api2/json/version"
    assert seen["auth"] is None  # the probe must not paint the estate token on the wire


def test_probe_counts_an_authorization_status_as_alive():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(401)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        ok, error = nodes._probe(_node(endpoint=f"http://127.0.0.1:{server.server_port}"))
    finally:
        server.shutdown()
    assert (ok, error) == (True, "")


def test_probe_reports_an_unreachable_endpoint():
    ok, error = nodes._probe(_node(endpoint="http://127.0.0.1:1"))
    assert ok is False and error


def test_health_records_last_ok_and_last_error(monkeypatch):
    probes = {"https://a.example:8006": (True, ""),
              "https://b.example:8006": (False, "URLError: unreachable")}
    monkeypatch.setattr(nodes, "_probe", lambda n: probes[n["endpoint"]])
    nodes.save([_node("a", endpoint="https://a.example:8006"),
                _node("b", endpoint="https://b.example:8006")], {})

    health = nodes.health(refresh=True)
    assert health["a"]["ok"] is True and health["a"]["last_ok"]
    assert health["a"]["last_error"] == ""
    assert health["b"]["ok"] is False and health["b"]["last_ok"] is None
    assert health["b"]["last_error"] == "URLError: unreachable"

    # A later failure keeps the earlier success time, so "last seen healthy" survives.
    ok_at = health["a"]["last_ok"]
    monkeypatch.setattr(nodes, "_probe", lambda n: (False, "HTTPError: 401"))
    health = nodes.health(refresh=True)
    assert health["a"]["ok"] is False
    assert health["a"]["last_ok"] == ok_at
    assert health["a"]["last_error"] == "HTTPError: 401"


def test_health_reads_the_recorded_result_without_probing(monkeypatch):
    calls = []
    monkeypatch.setattr(nodes, "_probe", lambda n: (calls.append(n["name"]), (True, ""))[1])
    nodes.save([_node("a")], {})
    nodes.health(refresh=True)
    assert nodes.health()["a"]["ok"] is True
    assert calls == ["a"]

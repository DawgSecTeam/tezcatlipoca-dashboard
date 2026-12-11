"""Comps API routes, offline: temp comps root, fixture catalog. Pins that the names the
routes reach into the engine (config_prompts.list_proxmox_templates, the catalog
constants) still resolve. Needs a sibling ../tezcatlipoca engine checkout for those
imports; skipped without one."""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
except ImportError:
    TestClient = None

REPO = Path(__file__).resolve().parent.parent
ENGINE = REPO.parent / "tezcatlipoca"


def _load_server():
    spec = importlib.util.spec_from_file_location("comps_api", REPO / "dashboard" / "comps_api.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipIf(TestClient is None, "fastapi/httpx not installed")
@unittest.skipIf(not (ENGINE / "common").is_dir(), "no sibling ../tezcatlipoca engine checkout")
class CompsRoutesTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ENGINE))
        sys.path.insert(0, str(ENGINE / "vendor" / "nakon"))
        self.addCleanup(lambda: sys.path.remove(str(ENGINE / "vendor" / "nakon")))
        self.addCleanup(lambda: sys.path.remove(str(ENGINE)))
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        (root / "competitions").mkdir()
        cat = root / "catalog.json"
        cat.write_text(json.dumps([{"name": "mysql", "platform": "linux",
                                    "category": "service", "script": "x"}]))
        env = patch.dict(os.environ, {"TEZ_WEBUI_CATALOG_FILE": str(cat),
                                      "TEZ_DASHBOARD_DATA": str(root),
                                      "TEZ_PROXMOX_ENDPOINT": "",
                                      "TEZ_PROXMOX_API_TOKEN": ""})
        env.start()
        self.addCleanup(env.stop)
        self.server = _load_server()
        self.server.COMPS = root / "competitions"
        self.client = TestClient(self.server.app)
        self.assertEqual(self.client.post("/api/comps", json={"id": "t1", "name": "T"}).status_code, 200)
        self.client.post("/api/comps/t1/boxes", json={"name": "web01", "last_octet": 4,
                                                      "template": "base-ubuntu24.04-fix"})

    def test_read_routes(self):
        self.assertEqual([c["id"] for c in self.client.get("/api/comps").json()], ["t1"])
        self.assertEqual(self.client.get("/api/comps/t1").status_code, 200)
        self.assertEqual(self.client.get("/api/comps/nope").status_code, 404)
        self.assertEqual(self.client.get("/api/comps/t1/packet").status_code, 200)
        self.assertEqual(self.client.put("/api/comps/t1/packet", json={"body": "# hi\n"}).status_code, 200)
        self.assertEqual(self.client.get("/api/catalog").status_code, 200)
        self.assertEqual(self.client.get("/api/catalog/mysql").status_code, 200)
        self.assertEqual(self.client.get("/api/catalog/zzz").status_code, 404)

    def test_inject_get_put_delete(self):
        self.assertEqual(self.client.put("/api/comps/t1/injects/01-a",
                                         json={"meta": {"title": "A"}, "body": "b"}).status_code, 200)
        self.assertEqual(self.client.get("/api/comps/t1/injects/01-a").status_code, 200)
        self.assertEqual(self.client.delete("/api/comps/t1/injects/01-a").status_code, 200)

    def test_templates_use_config_ops_when_live(self):
        r = self.client.get("/api/templates").json()
        self.assertIn("base-ubuntu24.04-fix", [t["name"] for t in r])
        with patch.dict(os.environ, {"TEZ_PROXMOX_ENDPOINT": "https://x",
                                     "TEZ_PROXMOX_API_TOKEN": "t"}), \
                patch("config.config_prompts.list_proxmox_templates", return_value=["live-tpl"]):
            r = self.client.get("/api/templates").json()
        self.assertTrue([t for t in r if t["name"] == "live-tpl" and t["live"]])

    def test_nodes_catalog_roundtrip_masks_tokens(self):
        self.assertEqual(self.client.get("/api/nodes").json()["nodes"], [])
        node = {"name": "node-a", "endpoint": "https://node-a.example:8006", "node": "pve1",
                "datastore": "store-a", "engine_base_vmid": 901, "token": "sec"}
        self.assertEqual(self.client.put("/api/nodes", json={"nodes": [node]}).status_code, 200)
        got = self.client.get("/api/nodes").json()["nodes"][0]
        self.assertTrue(got["has_token"])
        self.assertNotIn("token", got)
        bad = {"name": "x", "endpoint": "", "node": "pve1", "datastore": "store-a"}
        self.assertEqual(self.client.put("/api/nodes", json={"nodes": [bad]}).status_code, 400)

    def test_a_node_endpoint_edit_needs_a_token_for_the_new_host(self):
        """F-068: the masked round-trip must not move the stored estate token to a new host."""
        node = {"name": "node-a", "endpoint": "https://node-a.example:8006", "node": "pve1",
                "datastore": "store-a", "engine_base_vmid": 901, "token": "estate-token"}
        self.assertEqual(self.client.put("/api/nodes", json={"nodes": [node]}).status_code, 200)
        masked = self.client.get("/api/nodes").json()["nodes"][0]
        moved = {**masked, "endpoint": "https://attacker.example:8006"}
        r = self.client.put("/api/nodes", json={"nodes": [moved]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("changed its endpoint", r.json()["detail"])
        # Neither the failure nor any nodes read leaks the token back to the caller.
        self.assertNotIn("estate-token", json.dumps(self.client.get("/api/nodes").json()))
        self.assertEqual(self.client.get("/api/nodes").json()["nodes"][0]["endpoint"],
                         "https://node-a.example:8006")
        # The explicit reuse confirmation is the only way a changed host keeps it.
        r = self.client.put("/api/nodes", json={"nodes": [moved], "confirm_token_reuse": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn("estate-token", json.dumps(self.client.get("/api/nodes").json()))

    def test_nodes_response_carries_recorded_health(self):
        from dashboard import nodes as node_mod
        node_mod._health.clear()
        self.assertEqual(self.client.get("/api/nodes").json()["health"], {})
        node = {"name": "node-a", "endpoint": "https://node-a.example:8006", "node": "pve1",
                "datastore": "store-a", "token": "sec"}
        self.client.put("/api/nodes", json={"nodes": [node]})
        # GET serves the recorded result; the fake endpoint is never dialed by a page read.
        self.assertIsInstance(self.client.get("/api/nodes").json()["health"], dict)


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(TestClient is None, "fastapi/httpx not installed")
@unittest.skipIf(not (ENGINE / "common").is_dir(), "no sibling ../tezcatlipoca engine checkout")
class MissingCheckoutTest(unittest.TestCase):
    """A fresh install has no competitions clone (the runner makes it on the first run).

    Before 2026-11-06 every read raised FileNotFoundError, the SPA showed a bare
    "internal server error", and /api/health still said ok — so a broken install looked healthy.
    """

    def setUp(self):
        sys.path.insert(0, str(ENGINE))
        sys.path.insert(0, str(ENGINE / "vendor" / "nakon"))
        self.addCleanup(lambda: sys.path.remove(str(ENGINE / "vendor" / "nakon")))
        self.addCleanup(lambda: sys.path.remove(str(ENGINE)))
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {"TEZ_DASHBOARD_DATA": str(root),
                                      "TEZ_PROXMOX_ENDPOINT": "",
                                      "TEZ_PROXMOX_API_TOKEN": ""})
        env.start()
        self.addCleanup(env.stop)
        self.server = _load_server()
        self.server.COMPS = root / "competitions"   # deliberately never created
        self.client = TestClient(self.server.app)

    def test_comps_names_the_missing_checkout_instead_of_500ing(self):
        r = self.client.get("/api/comps")
        assert r.status_code == 503, r.status_code
        detail = r.json()["detail"]
        assert "competitions checkout is missing" in detail
        assert str(self.server.COMPS) in detail

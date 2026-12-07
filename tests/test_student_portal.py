from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import estate, student_portal
from dashboard.store import Store


def test_chooser_lists_published_ranges_and_excludes_operator_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("TEZ_STUDENT_PORTAL_HOST", "student.example")
    store = Store(tmp_path / "db.sqlite3")
    private = FastAPI()
    student_portal.register(private, store)
    active = {"portal_up": True, "run_id": "run-a", "portal_student_secret": "origin-key",
              "portal_origin": {key: "test" for key in ("host", "user", "key_path", "known_hosts")}}
    monkeypatch.setattr(estate, "load_flat", lambda _key: active)
    main = store.publish_student_range("comp-a", "/one", "run-a", "a" * 32, "<Spring>")
    assert store.publish_student_range("comp-a", "/two", "run-b", "b" * 32, "Alternate") is None
    store.publish_student_range("comp-b", "/three", "run-c", "c" * 32, "Stale run")

    with TestClient(private.state.student_app, base_url="https://student.example") as client:
        page = client.get("/")
        assert "&lt;Spring&gt;" in page.text
        assert "Alternate" not in page.text and "Stale run" not in page.text
        assert client.get("/event", params={"competition": main["id"]}, follow_redirects=False).status_code == 303
        for path in ("/api/health", "/api/ranges", "/docs", "/mcp",
                     f"/event/{main['id']}/api/admin/log", f"/event/{main['id']}/api/ops/requests"):
            assert client.get(path).status_code == 404
        store.unpublish_student_range("/one")
        assert "Spring" not in client.get("/").text
        assert client.get(f"/event/{main['id']}/").status_code == 404

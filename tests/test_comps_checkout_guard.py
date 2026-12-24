"""Guard: new-workspace actions refuse a dirty or stale definitions checkout.

Live 2026-12-23: an uncommitted pin on the dashboard host's comps checkout rode a
SUCCESSFUL ff-only pull into a deploy and failed it mid-plant (nginx and apache both
binding port 80). The pull succeeding says nothing about local modifications, so the
guard checks tracked-file dirt separately. Actions on an existing range must never be
blocked by it — teardown stays reachable.
"""

import subprocess

import pytest

from dashboard.runner import RunManager, RunRefused
from dashboard.store import Store


class _Bus:
    def publish(self, run_id, event):
        pass


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _manager(tmp_path, monkeypatch, pull_result=""):
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(RunManager, "ensure_repos", lambda self: None)
    monkeypatch.setattr(RunManager, "refresh_comps", lambda self: pull_result)
    monkeypatch.setattr(RunManager, "_run", lambda self, *a, **k: None)
    monkeypatch.setattr("dashboard.runner.missing_driver_deps", lambda: [])
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, _Bus())
    mgr.comps_repo = tmp_path / "competitions"
    repo = mgr.comps_repo
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "comp-a").mkdir()
    (repo / "comp-a" / "Compfile").write_text("name comp-a\n")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init")
    return mgr


def _dirty(mgr):
    (mgr.comps_repo / "comp-a" / "Compfile").write_text("name comp-a\n# local edit\n")


def test_deploy_refused_when_tracked_file_modified(tmp_path, monkeypatch):
    mgr = _manager(tmp_path, monkeypatch)
    _dirty(mgr)
    with pytest.raises(RunRefused, match="modified tracked files: comp-a/Compfile"):
        mgr.submit("comp-a", "deploy", engine_ref="main", params={"teams": 1})


def test_plan_and_fresh_scrim_refused_too(tmp_path, monkeypatch):
    mgr = _manager(tmp_path, monkeypatch)
    _dirty(mgr)
    with pytest.raises(RunRefused, match="not clean"):
        mgr.submit("comp-a", "plan", engine_ref="main", params={"teams": 1})
    with pytest.raises(RunRefused, match="not clean"):
        mgr.submit("comp-a", "scrim", engine_ref="main", params={"teams": 1})


def test_pull_failure_refused_even_when_clean(tmp_path, monkeypatch):
    mgr = _manager(tmp_path, monkeypatch, pull_result="boom: diverged")
    with pytest.raises(RunRefused, match="pull failed: boom"):
        mgr.submit("comp-a", "deploy", engine_ref="main", params={"teams": 1})


def test_clean_checkout_allows_deploy(tmp_path, monkeypatch):
    mgr = _manager(tmp_path, monkeypatch)
    run = mgr.submit("comp-a", "deploy", engine_ref="main", params={"teams": 1})
    assert run["state"] == "queued"


def test_untracked_new_competition_still_allowed(tmp_path, monkeypatch):
    mgr = _manager(tmp_path, monkeypatch)
    (mgr.comps_repo / "comp-new").mkdir()
    (mgr.comps_repo / "comp-new" / "Compfile").write_text("name comp-new\n")
    run = mgr.submit("comp-new", "deploy", engine_ref="main", params={"teams": 1})
    assert run["state"] == "queued"


def test_range_actions_not_blocked_by_dirt(tmp_path, monkeypatch):
    """verify/destroy act on the existing workspace copy; the guard must not fire."""
    mgr = _manager(tmp_path, monkeypatch)
    _dirty(mgr)
    with pytest.raises(RunRefused, match="nothing to verify"):
        mgr.submit("comp-a", "verify", engine_ref="main", params={})
    with pytest.raises(RunRefused, match="nothing to scrim"):
        mgr.submit("comp-a", "scrim", engine_ref="main", params={"skip_deploy": True})

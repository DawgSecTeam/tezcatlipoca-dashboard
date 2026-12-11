"""The driver child's environment: `opencode` must be findable by the harness's blue cycles.

Regression for the 2026-10-14 e2e preflight: a dashboard run spawns the drivers as children of
the systemd unit, whose PATH is `/usr/local/bin:/usr/bin` — while opencode installs itself into
`~/.opencode/bin`. Without a prepend every blue cycle execs `opencode`, fails rc=127, and the run
degrades to watchdog-only defense while still reporting a "successful" scrim.
"""

import json
import os
import subprocess
from pathlib import Path
from unittest import mock

import pytest

from dashboard import config
from dashboard.runner import RunManager, RunRefused, missing_driver_deps
from dashboard.store import Store


def test_driver_path_prepends_the_configured_bin(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "/usr/local/bin:/usr/bin")
    monkeypatch.setenv("TEZ_OPENCODE_BIN", "/opt/oc/bin")
    monkeypatch.setenv("HOME", str(tmp_path))          # no ~/.local/bin in the picture
    assert config.driver_path() == "/opt/oc/bin:/usr/local/bin:/usr/bin"


def test_driver_path_adds_the_users_local_bin(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "/usr/local/bin:/usr/bin")
    monkeypatch.setenv("TEZ_OPENCODE_BIN", "/opt/oc/bin")
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".local" / "bin").mkdir(parents=True)   # sshpass lives here
    assert config.driver_path() == "/opt/oc/bin:" + str(tmp_path / ".local" / "bin") + ":/usr/local/bin:/usr/bin"


def test_driver_path_is_idempotent(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "/opt/oc/bin:/usr/bin")
    monkeypatch.setenv("TEZ_OPENCODE_BIN", "/opt/oc/bin")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert config.driver_path() == "/opt/oc/bin:/usr/bin"


def test_empty_override_leaves_path_alone(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "/usr/local/bin:/usr/bin")
    monkeypatch.setenv("TEZ_OPENCODE_BIN", "")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert config.driver_path() == "/usr/local/bin:/usr/bin"


def test_default_comes_from_the_users_opencode_install(monkeypatch, tmp_path):
    monkeypatch.delenv("TEZ_OPENCODE_BIN", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".opencode" / "bin").mkdir(parents=True)
    assert config.opencode_bin() == str(tmp_path / ".opencode" / "bin")


def test_the_spawned_driver_gets_the_prepended_path(monkeypatch, tmp_path):
    """End of the contract: what the child actually receives."""
    monkeypatch.setenv("PATH", "/usr/local/bin:/usr/bin")
    monkeypatch.setenv("TEZ_OPENCODE_BIN", "/opt/oc/bin")
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    store = Store(tmp_path / "db.sqlite3")
    manager = RunManager(store, None)
    manager.data = tmp_path
    manager.runs_dir = tmp_path / "runs"
    manager.runs_dir.mkdir(parents=True, exist_ok=True)
    comp = tmp_path / "data" / "competitions" / "mini"
    comp.mkdir(parents=True)
    (comp / "Compfile").write_text("name mini\n")
    run_dir = tmp_path / "runs" / "run-xyz"
    run_dir.mkdir(parents=True)
    record = store.create_run("run-xyz", "mini", "scrim", "main", {},
                              run_dir, run_dir / "run.log")
    manager._emit = lambda *a, **k: None
    captured = {}

    class FakeProc:
        pid = 4242

        @staticmethod
        def poll():
            return 0

        @staticmethod
        def wait():
            return 0

        # subprocess.run() (the runner's `git worktree prune` in its finally block) goes
        # through the same patched Popen, so it must look enough like one.
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, *a, **kw):
            return b"", b""

    def fake_popen(cmd, **kw):
        captured.update(kw)
        return FakeProc()

    monkeypatch.setattr(RunManager, "_provision_worktree",
                        lambda self, worktree, ref, rd: (Path(worktree).mkdir(parents=True,
                                                                  exist_ok=True),
                                                         {"ref": "origin/main",
                                                          "commit": "0" * 40})[1])
    monkeypatch.setattr("dashboard.runner.build_command",
                        lambda action, comp_id, ws, params, nodes_file=None: ["python3", "-c", "pass"])
    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    # ...and the runner's `git worktree prune` in its finally block talks to subprocess.run,
    # which would otherwise reach into the fake process.
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: None)
    manager._run(record, comp, "main")
    assert captured["env"]["PATH"].startswith("/opt/oc/bin:"), captured["env"]["PATH"]
    assert captured["env"]["PYTHONUNBUFFERED"] == "1"
    assert captured["stdin"] is subprocess.DEVNULL
    assert captured["start_new_session"] is True
    assert captured["cwd"].endswith("engine")
    # The per-run boundary hold: the path is the run's own dir, never the shared workspace.
    assert captured["env"]["TEZ_PAUSE_FILE"] == str(run_dir / "pause")
    # The deploy banner prints credentials; the captured log must be redacted and private.
    assert captured["env"]["TEZ_REDACT_CONSOLE"] == "1"
    # start_new_session makes the child its own process-group leader: F-094's restart kill
    # needs that group id recorded, not just the pid.
    row = store.get_run("run-xyz")
    assert row["pid"] == 4242 and row["pgid"] == 4242


def test_driver_env_materializes_the_public_key_beside_the_private_one(tmp_path, monkeypatch):
    """bad-auto reads `<deploy.ssh_key>.pub`; a run host may hold only the private half, and
    the assume-breach red01 deploy died on that FileNotFoundError after the range was built."""
    from dashboard import config
    from dashboard.runner import RunManager

    key = tmp_path / "proxmox"
    key.write_text("PRIVATE\n")
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "engine_proxmox_file", lambda: key)
    monkeypatch.setattr(config, "driver_path", lambda: "/usr/bin")
    monkeypatch.setenv("TEZ_SSH_PUBLIC_KEY", "ssh-ed25519 AAAA test@host")

    env = RunManager(store=None, bus=None)._driver_env()

    assert env["TEZ_SSH_PRIVATE_KEY_PATH"] == str(key)
    assert (tmp_path / "proxmox.pub").read_text().strip() == "ssh-ed25519 AAAA test@host"



def test_missing_driver_deps_reports_what_this_interpreter_lacks():
    def no_such(name):
        raise ModuleNotFoundError(name)

    from dashboard.runner import DRIVER_DEPS
    assert missing_driver_deps(spec=no_such) == list(DRIVER_DEPS)


def test_missing_driver_deps_is_empty_for_a_complete_venv():
    assert missing_driver_deps() == []


def test_submit_refuses_when_a_driver_dep_is_missing(monkeypatch, tmp_path):
    """A stale service venv must cost a refusal at submit, not a dead deploy minutes later."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    comp = tmp_path / "data" / "competitions" / "mini"
    comp.mkdir(parents=True)
    (comp / "Compfile").write_text("name mini\n")
    store = Store(tmp_path / "db.sqlite3")
    manager = RunManager(store, None)
    manager.runs_dir = tmp_path / "runs"
    manager.runs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(RunManager, "ensure_repos", lambda self: None)
    monkeypatch.setattr(RunManager, "refresh_comps", lambda self: None)
    monkeypatch.setattr("dashboard.runner.missing_driver_deps", lambda: ["toml"])
    with pytest.raises(RunRefused) as raised:
        manager.submit("mini", "scrim", "main", {"teams": 1})
    assert "toml" in str(raised.value)
    assert "requirements.txt" in str(raised.value)
    assert store.list_runs() == [], "a refused submit must not leave a run record"


def test_driver_env_forces_an_absolute_ssh_key_path(monkeypatch, tmp_path):
    """A relative key path is resolved against the worktree by the engine and recorded in state,
    so it must never reach a driver relative (it made the range un-destroyable once the worktree
    was gone: teardown could not find `<worktree>/proxmox`)."""
    key = tmp_path / "tez-proxmox"
    key.write_text("KEY")
    monkeypatch.setattr(config, "engine_proxmox_file", lambda: key)
    monkeypatch.setenv("TEZ_SSH_PRIVATE_KEY_PATH", "../proxmox")
    mgr = RunManager(store=None, bus=None)
    env = mgr._driver_env()
    assert env["TEZ_SSH_PRIVATE_KEY_PATH"] == str(key.resolve())
    assert env["PYTHONUNBUFFERED"] == "1"


def test_driver_env_leaves_the_path_alone_without_a_key_file(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "engine_proxmox_file", lambda: tmp_path / "missing")
    monkeypatch.setenv("TEZ_SSH_PRIVATE_KEY_PATH", "/already/absolute")
    mgr = RunManager(store=None, bus=None)
    assert mgr._driver_env()["TEZ_SSH_PRIVATE_KEY_PATH"] == "/already/absolute"


def test_driver_env_points_the_engine_flush_at_the_run_dir(tmp_path, monkeypatch):
    # A6: the engine's teardown copies the test folder to $TEZ_EVIDENCE_DIR before
    # destroying the comp workspace, so evidence outlives the workspace it lived in.
    from dashboard import config
    from dashboard.runner import RunManager
    monkeypatch.setattr(config, "driver_path", lambda: "/usr/bin")
    env = RunManager(store=None, bus=None)._driver_env(run_dir=tmp_path)
    assert env["TEZ_EVIDENCE_DIR"] == str(tmp_path / "evidence")
    assert "TEZ_EVIDENCE_DIR" not in RunManager(store=None, bus=None)._driver_env()


def test_artifacts_root_falls_back_to_the_flushed_copy(tmp_path, monkeypatch):
    # A6: after destroy deletes the comp workspace, get_artifacts must still find the
    # evidence tree — the engine copied it to run_dir/evidence first.
    from dashboard.runner import artifacts_root
    run_dir = tmp_path / "runs" / "run-9"
    (run_dir / "evidence" / "scrim-1").mkdir(parents=True)
    run = {"run_dir": str(run_dir), "params": {"_destroy_comp_dir": str(tmp_path / "gone")}}
    assert artifacts_root(run) == run_dir / "evidence"
    # a live workspace still wins — the fallback never shadows the original
    ws = tmp_path / "live"
    (ws / ".automated-tests").mkdir(parents=True)
    run["params"]["_destroy_comp_dir"] = str(ws)
    assert artifacts_root(run) == ws / ".automated-tests"


@pytest.mark.parametrize("explicit_workspace", [True, False])
def test_a_followup_action_takes_the_platform_its_workspace_records(
        monkeypatch, tmp_path, explicit_workspace):
    """verify/destroy/scrim on a gcp range submit without a platform: the workspace's own
    record must supply it, or _driver_env never materializes the service-account key and the
    driver refuses at its gcp identity gate."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    comp = tmp_path / "data" / "competitions" / "mini"
    comp.mkdir(parents=True)
    (comp / "Compfile").write_text("name mini\n")
    ws = tmp_path / "runs" / "run-a" / "comp"
    ws.mkdir(parents=True)
    (ws / "estate-state.json").write_text(json.dumps(
        {"identity": {"comp_name": "mini", "run_id": "run-a", "platform": "gcp"},
         "resources": []}))
    store = Store(tmp_path / "db.sqlite3")
    run_dir = ws.parent
    store.create_run("run-a", "mini", "deploy", "main", {}, run_dir, run_dir / "run.log")
    store.update_run("run-a", state="succeeded", returncode=0)
    manager = RunManager(store, None)
    manager._emit = lambda *a, **k: None
    manager.runs_dir = tmp_path / "runs"
    monkeypatch.setattr(RunManager, "ensure_repos", lambda self: None)
    monkeypatch.setattr(RunManager, "refresh_comps", lambda self: None)
    monkeypatch.setattr("dashboard.runner.missing_driver_deps", lambda: [])
    captured = {}
    monkeypatch.setattr(RunManager, "_run",
                        lambda self, record, *a, **k: captured.update(record))
    (ws / "Compfile").write_text("name mini\n")
    params = {"comp_dir": str(ws)} if explicit_workspace else {}
    manager.submit("mini", "destroy", "main", params)
    assert captured["params"]["platform"] == "gcp"

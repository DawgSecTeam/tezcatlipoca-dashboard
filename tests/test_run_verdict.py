"""A run's verdict comes from the evidence set it produced, never from a neighbour's.

Pinned here: the time-in-workspace attribution rule (three archived run records were
mislabelled by inheritance), the `_finish` write, and the public run view the board reads.
"""

import json
import time
from pathlib import Path

import pytest

from dashboard import evidence, ranges
from dashboard.runner import RunManager
from dashboard.store import Store


class _Bus:
    def publish(self, run_id, event):
        pass


def _set(root, key, verdict, score, gates, created, run_id="run-abc12345"):
    folder = Path(root) / key
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "test.json").write_text(json.dumps({
        "kind": "scrim", "run_id": run_id, "created_at": created,
        "verdict": {"status": verdict, "score": score,
                    "gates_passed": gates[0], "gates_failed": gates[1], "gates_na": gates[2]},
    }))
    return folder


def test_latest_verdict_reads_a_set_written_while_the_run_held_the_workspace(tmp_path):
    created = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(1000))
    _set(tmp_path / "evidence", "run-abc12345-run2", "NO INTERACTION", 0, (7, 5, 0), created)
    found = evidence.latest_verdict(tmp_path, started_at=900, ended_at=1400)
    assert found["verdict"] == "NO INTERACTION" and found["score"] == 0
    assert found["gates"] == {"pass": 7, "fail": 5, "na": 0}
    assert found["key"] == "run-abc12345-run2"


def test_a_set_from_another_run_in_the_same_workspace_is_not_inherited(tmp_path):
    """The run-c70db885 shape: a clean deploy must not carry a later scrim's FAILED RUN."""
    old = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(5000))
    _set(tmp_path / "comp" / ".automated-tests", "run-other", "FAILED RUN", 0, (6, 6, 0), old)
    assert evidence.latest_verdict(tmp_path, started_at=1000, ended_at=1400) is None


def test_the_newest_eligible_set_wins(tmp_path):
    first = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(1000))
    second = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(1200))
    _set(tmp_path / "evidence", "run-a-run2", "NOT READY", 3, (7, 5, 0), first)
    _set(tmp_path / "evidence", "run-a-run3", "GREEN", 14, (10, 0, 0), second)
    assert evidence.latest_verdict(tmp_path, 900, 1400)["verdict"] == "GREEN"


def test_finish_records_the_verdict_on_the_run(tmp_path, monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, _Bus())
    run_dir = tmp_path / "data" / "runs" / "run-x"
    run_dir.mkdir(parents=True)
    (run_dir / "run.log").write_text("")
    store.create_run("run-x", "comp-a", "scrim", "main", {}, run_dir, run_dir / "run.log")
    started = time.time() - 600
    store.update_run("run-x", state="running", started_at=started)
    created = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started + 60))
    _set(run_dir / "evidence", "run-x-run2", "NOT READY", 5, (8, 3, 0), created, run_id="run-x")

    mgr._finish("run-x", 0)

    row = store.get_run("run-x")
    assert row["state"] == "succeeded"
    assert row["verdict"] == "NOT READY" and row["score"] == 5
    assert json.loads(row["gates"]) == {"pass": 8, "fail": 3, "na": 0}
    assert row["evidence_key"] == "run-x-run2" and row["engine_run_id"] == "run-x"
    assert "verdict: NOT READY" in (run_dir / "run.log").read_text()
    assert ranges.run_view(row)["verdict"] == "NOT READY"


def test_a_run_without_a_scrim_has_no_verdict(tmp_path, monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, _Bus())
    run_dir = tmp_path / "data" / "runs" / "run-y"
    run_dir.mkdir(parents=True)
    store.create_run("run-y", "comp-a", "deploy", "main", {}, run_dir, run_dir / "run.log")
    store.update_run("run-y", state="running", started_at=time.time() - 60)
    mgr._finish("run-y", 0)
    row = store.get_run("run-y")
    assert row["state"] == "succeeded" and row["verdict"] is None


def test_a_set_naming_another_launcher_is_rejected_even_inside_the_window(tmp_path):
    """The run-d64dd282 shape: its folder was created by run-55484d0c's scrim and scored two
    days later. Timing alone would accept it; the worktree says whose it is."""
    folder = tmp_path / "comp" / ".automated-tests" / "run-c0f795c7"
    folder.mkdir(parents=True)
    created = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(1000))
    (folder / "test.json").write_text(json.dumps({
        "run_id": "run-c0f795c7", "created_at": created,
        "created_by": {"worktree": "/data/runs/run-55484d0c/engine"},
        "verdict": {"status": "NO INTERACTION", "gates_passed": 2, "gates_failed": 7}}))
    assert evidence.latest_verdict(tmp_path, 900, 1400, run_id="run-d64dd282") is None
    found = evidence.latest_verdict(tmp_path, 900, 1400, run_id="run-55484d0c")
    assert found and found["verdict"] == "NO INTERACTION"


def test_failed_run_gets_a_reason_from_its_own_log(tmp_path, monkeypatch):
    """A driver that exits non-zero without raising must still say why."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, _Bus())
    run_dir = tmp_path / "data" / "runs" / "run-z"
    run_dir.mkdir(parents=True)
    (run_dir / "run.log").write_text(
        "$ create-competition.py --comp-dir /ws\n"
        "RuntimeError: red01 vmid 1661 never accepted SSH at 10.0.0.247\n"
        "[dashboard] failed rc=1\n")
    store.create_run("run-z", "comp-a", "deploy", "main", {}, run_dir, run_dir / "run.log")
    store.update_run("run-z", state="running", started_at=time.time() - 30)
    mgr._finish("run-z", 1)
    row = store.get_run("run-z")
    assert row["state"] == "failed"
    assert "never accepted SSH" in row["error"]
    assert "password" not in row["error"].lower() or "<redacted>" in row["error"].lower()


def test_finish_scrubs_estate_secrets_from_the_run_log(tmp_path, monkeypatch):
    """The deploy banner wrote admin/team passwords into run.log; the last-resort scrub must
    catch what the driver printed, without touching text that merely looks similar."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    store = Store(tmp_path / "db.sqlite3")
    mgr = RunManager(store, _Bus())
    run_dir = tmp_path / "data" / "runs" / "run-s"
    comp = run_dir / "comp"
    comp.mkdir(parents=True)
    (comp / "estate-state.json").write_text(json.dumps({
        "identity": {"comp_name": "c", "run_id": "run-engine-1"},
        "secrets": {"admin_password": "gH+YZyqDCx3lx-", "box_password": "n0t_sus1"},
        "run": {"last_phase": 8}}))
    log = run_dir / "run.log"
    log.write_text("Admin login: admin / gH+YZyqDCx3lx-\n"
                   "Box login: blueteam / n0t_sus1\n"
                   "harmless: the password policy is short\n")
    store.create_run("run-s", "comp-a", "deploy", "main", {}, run_dir, log)
    store.update_run("run-s", state="running", started_at=time.time() - 30)
    mgr._finish("run-s", 0)
    text = log.read_text()
    assert "gH+YZyqDCx3lx-" not in text and "n0t_sus1" not in text
    assert text.count("<redacted>") == 2
    assert "password policy is short" in text, "short words must not be mangled"


def test_diagnosis_flags_a_clean_exit_with_a_failed_verdict(tmp_path, monkeypatch):
    """The board must not read `succeeded` as a passing rehearsal."""
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    from dashboard import diagnose
    store = Store(tmp_path / "db.sqlite3")
    run_dir = tmp_path / "data" / "runs" / "run-v"
    run_dir.mkdir(parents=True)
    (run_dir / "run.log").write_text("[dashboard] succeeded rc=0\n")
    store.create_run("run-v", "comp-a", "scrim", "main", {}, run_dir, run_dir / "run.log")
    store.update_run("run-v", state="succeeded", returncode=0, started_at=time.time() - 60,
                     ended_at=time.time(), verdict="NO INTERACTION", score=None,
                     evidence_key="run-v-run2")
    out = diagnose.diagnose_run(store, store.get_run("run-v"))
    codes = [f["code"] for f in out["findings"]]
    assert "verdict_not_green" in codes
    assert "NO INTERACTION" in out["findings"][0]["title"] or \
        "NO INTERACTION" in " ".join(f["detail"] for f in out["findings"])

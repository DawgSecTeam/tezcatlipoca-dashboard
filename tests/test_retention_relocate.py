"""Bulk relocation: the 2026-12-01 archive as a repeatable, retire-respecting code path.

The move is deletion-free, and the only thing it refuses to touch is a workspace whose range
is live or building — that workspace holds the estate document every teardown reads. These
tests pin: the live-range guard, the path rewrite the board depends on, idempotency, and the
in-flight refusal.
"""

import json

import pytest

from dashboard import ranges, retention
from dashboard.store import Store

DATA = None


def _run(store, data, run_id, action="deploy", state="succeeded", params=None, ws=True):
    run_dir = data / "runs" / run_id
    comp = run_dir / "comp"
    if ws:
        comp.mkdir(parents=True, exist_ok=True)
        (comp / "Compfile").write_text("name comp-a\n")
    store.create_run(run_id, "comp-a", action, "main", params or {"teams": 1}, run_dir,
                     run_dir / "run.log")
    store.update_run(run_id, state=state, returncode=0 if state == "succeeded" else 1)
    return run_dir, comp


def _estate(comp, run_id, vms=True):
    (comp / "estate-state.json").write_text(json.dumps({
        "schema_version": 1,
        "identity": {"comp_name": "comp-a", "run_id": run_id},
        "resources": ([{"kind": "engine", "node": "pve", "name": "scoring-engine",
                        "vmid": 900, "bridge": None, "tags": ["tezcatlipoca"],
                        "at": "t"}] if vms else []),
    }))


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("TEZ_DASHBOARD_DATA", str(tmp_path / "data"))
    data = tmp_path / "data"
    (data / "runs").mkdir(parents=True)
    store = Store(data / "dashboard.sqlite3")
    return store, data


def test_relocate_moves_dead_runs_and_keeps_a_live_range(tmp_path, monkeypatch):
    store, data = _setup(tmp_path, monkeypatch)
    live_dir, live_comp = _run(store, data, "run-live")
    _estate(live_comp, "run-live")
    store.update_run("run-live", state="succeeded")
    dead_dir, dead_comp = _run(store, data, "run-dead", state="failed",
                               params={"comp_dir": str(data / "runs" / "run-dead" / "comp")})
    _estate(dead_comp, "run-dead", vms=False)

    plan = retention.plan_relocate(store, data_dir=data, archive_dir=tmp_path / "arc")
    moving = [src.name for src, _, _ in plan["moves"]]
    assert moving == ["run-dead"], "a live range's workspace must never be a move candidate"
    assert [e.name for e, _ in plan["kept"]] == ["run-live"]

    out = retention.relocate(store, data_dir=data, archive_dir=tmp_path / "arc", apply=True)
    assert set(out["moved"]) == {"run-dead"}
    assert not dead_dir.exists() and (tmp_path / "arc").is_dir()
    moved_to = next((tmp_path / "arc").rglob("run-dead"))
    assert moved_to.is_dir() and (moved_to / "comp" / "estate-state.json").exists()
    # The range the guard protects is untouched.
    assert live_dir.exists() and (live_comp / "estate-state.json").exists()

    row = store.get_run("run-dead")
    assert row["run_dir"] == str(moved_to)
    assert row["log_path"] == str(moved_to / "run.log")
    assert row["params"]["comp_dir"] == str(moved_to / "comp")
    manifest = json.loads((tmp_path / "arc" / retention.MANIFEST).read_text())
    assert manifest["moved"] == {"run-dead": str(moved_to)}


def test_relocate_is_idempotent(tmp_path, monkeypatch):
    store, data = _setup(tmp_path, monkeypatch)
    dead_dir, dead_comp = _run(store, data, "run-dead", state="failed")
    _estate(dead_comp, "run-dead", vms=False)
    retention.relocate(store, data_dir=data, archive_dir=tmp_path / "arc", apply=True)
    second = retention.relocate(store, data_dir=data, archive_dir=tmp_path / "arc",
                                apply=False)
    assert second["would_move"] == [], "a moved run must not be a candidate again"


def test_relocate_refuses_while_a_run_is_in_flight(tmp_path, monkeypatch):
    store, data = _setup(tmp_path, monkeypatch)
    _run(store, data, "run-busy", state="running")
    with pytest.raises(retention.RetentionRefused, match="in flight"):
        retention.relocate(store, data_dir=data, archive_dir=tmp_path / "arc", apply=True)
    assert (data / "runs" / "run-busy").exists(), "nothing may move before the refusal"


def test_relocate_dry_run_touches_nothing(tmp_path, monkeypatch):
    store, data = _setup(tmp_path, monkeypatch)
    dead_dir, dead_comp = _run(store, data, "run-dead", state="failed")
    _estate(dead_comp, "run-dead", vms=False)
    out = retention.relocate(store, data_dir=data, archive_dir=tmp_path / "arc")
    assert out["applied"] is False and out["would_move"]
    assert dead_dir.exists() and not (tmp_path / "arc").exists()


def test_archive_run_still_gates_on_retirement(tmp_path, monkeypatch):
    """The per-run move keeps its retire check: a failed range is not archived by `run-…`."""
    store, data = _setup(tmp_path, monkeypatch)
    _run(store, data, "run-dead", state="failed")
    with pytest.raises(retention.RetentionRefused, match="not retired"):
        retention.archive_run(store, "run-dead", data_dir=data)

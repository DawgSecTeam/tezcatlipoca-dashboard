from types import SimpleNamespace

import pytest

from dashboard import runner
from dashboard.runner import RunRefused, build_command


def test_deploy_command_carries_flags():
    cmd = build_command("deploy", "comp-a", "/ws", {"teams": 3, "scoring_vmid": 1300,
                                                    "engine_node": "node-a"})
    assert cmd[1] == "create-competition.py"
    assert cmd[cmd.index("--comp-dir") + 1] == "/ws"
    assert cmd[cmd.index("--competition") + 1] == "comp-a"
    assert cmd[cmd.index("--teams") + 1] == "3"
    assert cmd[cmd.index("--scoring-vmid") + 1] == "1300"
    assert "--yes" in cmd and "--plan-only" not in cmd


def test_deploy_can_give_a_run_its_own_team_block_and_mgmt_ip():
    # Two ranges of one competition on one node: the shared engine env pins one
    # TEZ_TEAM_IDENTIFIERS block and one engine mgmt IP, so without these flags the
    # second range can only collide (2026-10-14).
    cmd = build_command("deploy", "comp-a", "/ws", {"teams": 1, "team_identifiers": "130",
                                                    "engine_mgmt_ip": "10.0.0.251"})
    assert cmd[cmd.index("--team-identifiers") + 1] == "130"
    assert cmd[cmd.index("--engine-mgmt-ip") + 1] == "10.0.0.251"
    # absent -> the engine keeps the env/catalog defaults, exactly as before
    plain = build_command("deploy", "comp-a", "/ws", {"teams": 1})
    assert "--team-identifiers" not in plain and "--engine-mgmt-ip" not in plain


def test_plan_and_verify_and_destroy_shapes():
    plan = build_command("plan", "c", "/ws", {"teams": 2})
    assert "--plan-only" in plan
    verify = build_command("verify", "c", "/ws", {})
    assert verify[1] == "verify-competition.py" and verify[2] == "/ws"
    destroy = build_command("destroy", "c", "/ws", {"teams_only": True})
    assert destroy[1] == "destroy-competition.py" and "--teams-only" in destroy


def test_scrim_can_place_its_own_deploy_stage():
    # A scrim stages a full deploy; while another range holds the shared env's engine vmid,
    # team block or management IP, that deploy has to be told where to go.
    scrim = build_command("scrim", "c", "/ws", {"teams": 1, "scoring_vmid": 1300,
                                                "team_identifiers": "130",
                                                "engine_mgmt_ip": "10.0.0.248"})
    assert scrim[scrim.index("--scoring-vmid") + 1] == "1300"
    assert scrim[scrim.index("--team-identifiers") + 1] == "130"
    assert scrim[scrim.index("--engine-mgmt-ip") + 1] == "10.0.0.248"
    plain = build_command("scrim", "c", "/ws", {"teams": 1})
    for flag in ("--scoring-vmid", "--team-identifiers", "--engine-mgmt-ip"):
        assert flag not in plain


def test_scrim_forwards_a_second_blue_endpoint():
    # blue lanes spread across gateway models contend on separate LLM locks, not one —
    # but only if the API can actually reach team2's own model (the flags the engine's
    # blue_ep needs were missing from the scrim whitelist).
    scrim = build_command("scrim", "c", "/ws", {"teams": 2, "blue_model": "qwen3.8-flash-next",
                                                 "blue2_base_url": "https://litellm.dawgsec.com/v1",
                                                 "blue2_model": "qwen3.8-27b"})
    assert scrim[scrim.index("--blue-model") + 1] == "qwen3.8-flash-next"
    assert scrim[scrim.index("--blue2-base-url") + 1] == "https://litellm.dawgsec.com/v1"
    assert scrim[scrim.index("--blue2-model") + 1] == "qwen3.8-27b"


def test_scrim_and_redeploy_shapes():
    scrim = build_command("scrim", "c", "/ws", {"teams": 2, "duration_min": 45,
                                                "from_template": "agent-scrim", "new": "c"})
    assert scrim[1] == "run-agent-scrim.py"
    assert scrim[scrim.index("--from-template") + 1] == "agent-scrim"
    assert "--new" in scrim and scrim[scrim.index("--duration-min") + 1] == "45"
    redeploy = build_command("redeploy", "c", "/ws", {"mode": "reset", "boxes": "web01"})
    assert redeploy[1] == "redeploy-competition.py"
    assert redeploy[redeploy.index("--mode") + 1] == "reset"
    assert redeploy[redeploy.index("--boxes") + 1] == "web01"


def test_extra_args_forward_harness_knobs_and_refuse_runner_owned_flags():
    # `extra_args` is the documented way to pass harness knobs on to the driver...
    cmd = build_command("verify", "c", "/ws", {"extra_args": ["--red-storage", "pool-a"]})
    assert cmd[-2:] == ["--red-storage", "pool-a"]
    # ...but never a flag that decides which workspace/identity the driver acts on: they are
    # appended AFTER the queue's own flags and argparse keeps the last value (F-069).
    for flag in ("--comp-dir", "--engine-ip", "--teams", "--scoring-vmid",
                 "--team-identifiers", "--nodes", "--platform"):
        with pytest.raises(RunRefused):
            build_command("verify", "c", "/ws", {"extra_args": [flag, "victim"]})
        with pytest.raises(RunRefused):
            build_command("verify", "c", "/ws", {"extra_args": [f"{flag}=victim"]})
    with pytest.raises(RunRefused):
        build_command("nuke", "c", "/ws", {})


def test_deploy_carries_the_runs_nodes_file():
    cmd = build_command("deploy", "c", "/ws", {"teams": 1}, "/run/nodes.json")
    assert cmd[cmd.index("--nodes") + 1] == "/run/nodes.json"
    # nothing selected -> single-node from .env stays the default
    assert "--nodes" not in build_command("deploy", "c", "/ws", {"teams": 1})
    # companion ops resolve the workspace's recorded placement; they do not take the list
    assert "--nodes" not in build_command("verify", "c", "/ws", {}, "/run/nodes.json")


def test_scrim_carries_the_runs_nodes_file():
    # the scrim action drives a deploy stage; without the flag that stage landed on the
    # env's host while the UI showed the selected nodes
    cmd = build_command("scrim", "c", "/ws", {"teams": 1}, "/run/nodes.json")
    assert cmd[cmd.index("--nodes") + 1] == "/run/nodes.json"


def test_run_nodes_file_and_driver_env(tmp_path, monkeypatch):
    from dashboard import config, nodes as nodes_mod
    from dashboard.runner import RunManager

    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    nodes_mod.save([{"name": "node-a", "endpoint": "https://node-a.example:8006",
                     "node": "pve1", "datastore": "store-a", "engine_base_vmid": 901,
                     "token": "sec"}], {})
    (tmp_path / "run").mkdir()
    mgr = RunManager(store=None, bus=None)

    path = mgr._run_nodes_file({"nodes": ["node-a"]}, tmp_path / "run")
    import json as _json
    written = _json.loads(path.read_text())
    assert written["nodes"][0]["token_env"] == "TEZ_NODE_TOKEN_NODE_A"
    assert "sec" not in path.read_text()
    assert mgr._run_nodes_file({}, tmp_path / "run") is None

    # every catalog token rides the child env, so a later verify/destroy can resolve it
    assert mgr._driver_env()["TEZ_NODE_TOKEN_NODE_A"] == "sec"


def test_a_transient_fetch_reset_is_retried(monkeypatch):
    """GitHub resets the odd connection; one reset refused three runs in one evening."""
    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=1 if len(calls) == 1 else 0, stderr="reset")

    monkeypatch.setattr(runner.subprocess, "run", fake)
    monkeypatch.setattr(runner.time, "sleep", lambda s: None)
    out = runner._fetch_origin("/repo")
    assert len(calls) == 2 and out.returncode == 0


def test_a_persistent_fetch_failure_still_refuses(monkeypatch):
    monkeypatch.setattr(runner.subprocess, "run",
                        lambda cmd, **kw: SimpleNamespace(returncode=128, stderr="reset"))
    monkeypatch.setattr(runner.time, "sleep", lambda s: None)
    assert runner._fetch_origin("/repo").returncode == 128


def test_deploy_carries_the_platform_and_refuses_unknown_ones():
    gcp = build_command("deploy", "c", "/ws", {"teams": 1, "platform": "gcp"})
    assert gcp[gcp.index("--platform") + 1] == "gcp"
    # absent -> proxmox stays the default and the flag stays out (existing runs unchanged)
    assert "--platform" not in build_command("deploy", "c", "/ws", {"teams": 1})
    with pytest.raises(RunRefused):
        build_command("deploy", "c", "/ws", {"teams": 1, "platform": "vmware"})


def test_a_gcp_node_name_cannot_be_selected_into_a_nodes_file(tmp_path, monkeypatch):
    from dashboard import config, nodes as nodes_mod
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    nodes_mod.save([
        {"name": "node-a", "endpoint": "https://a:8006", "node": "pve", "datastore": "s"},
        {"name": "gc-one", "platform": "gcp", "project": "p", "zone": "us-central1-a",
         "credentials": "{}"},
    ], {})
    with pytest.raises(ValueError) as caught:
        nodes_mod.run_list(nodes_mod.load(), ["gc-one"])
    assert "take no node list" in str(caught.value)


def test_driver_env_materializes_the_gcp_credentials_per_run(tmp_path, monkeypatch):
    from dashboard import config, nodes as nodes_mod
    from dashboard.runner import RunManager
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "engine_proxmox_file", lambda: "")
    nodes_mod.save([
        {"name": "gc-one", "platform": "gcp", "project": "p", "zone": "us-central1-a",
         "credentials": "{\"project_id\": \"t\"}"},
    ], {})
    (tmp_path / "run").mkdir()
    mgr = RunManager(store=None, bus=None)
    env = mgr._driver_env({"platform": "gcp"}, tmp_path / "run")
    sa = tmp_path / "run" / "gcp-sa.json"
    assert env["TEZ_GCP_CREDENTIALS_PATH"] == str(sa)
    assert env["TEZ_GCP_ZONE"] == "us-central1-a"
    assert sa.read_text() == "{\"project_id\": \"t\"}"
    assert (sa.stat().st_mode & 0o777) == 0o600
    # a proxmox run must not materialize anything gcp-shaped
    plain = mgr._driver_env()
    assert "TEZ_GCP_CREDENTIALS_PATH" not in plain


def test_driver_env_refuses_a_gcp_run_without_a_catalog_entry(tmp_path, monkeypatch):
    from dashboard import config, nodes as nodes_mod
    from dashboard.runner import RunManager
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "engine_proxmox_file", lambda: "")
    nodes_mod.save([
        {"name": "node-a", "endpoint": "https://a:8006", "node": "pve", "datastore": "s"},
    ], {})
    (tmp_path / "run").mkdir()
    with pytest.raises(RunRefused) as caught:
        RunManager(store=None, bus=None)._driver_env({"platform": "gcp"}, tmp_path / "run")
    assert "no gcp target" in str(caught.value)


def test_scrim_carries_a_per_run_cycle_cap():
    # A real incident cycle costs 20-30 min on this endpoint, so the 600 s default cut every
    # cycle before it could log, restore or submit. The cap has to be reachable from the queue.
    scrim = build_command("scrim", "c", "/ws", {"teams": 2, "duration_min": 120,
                                                "cycle_timeout": 1800})
    assert scrim[scrim.index("--cycle-timeout") + 1] == "1800"


def test_resume_deploy_forwards_identity_knobs(tmp_path, monkeypatch):
    # a resume without them plans DEFAULT slots and its own collision preflight
    # refuses the run's LIVE range (run-ffc3e740, 2026-11-13 night)
    ws = tmp_path / "comp"
    ws.mkdir()
    monkeypatch.setattr(runner.estate, "load_flat",
                        lambda p: {"last_phase": 6, "hold_start": False})
    cmd = runner.build_command("resume_deploy", "cde-2026", str(ws), {
        "scoring_vmid": 1278, "team_identifiers": "127,128",
        "engine_mgmt_ip": "10.0.0.251"})
    joined = " ".join(cmd)
    assert "--from-phase 7" in joined
    assert "--scoring-vmid 1278" in joined
    assert "--team-identifiers 127,128" in joined
    assert "--engine-mgmt-ip 10.0.0.251" in joined


def test_resume_forwards_force_from_phase(tmp_path, monkeypatch):
    ws = tmp_path / "comp"
    ws.mkdir()
    monkeypatch.setattr(runner.estate, "load_flat",
                        lambda p: {"last_phase": 0, "hold_start": False})
    cmd = runner.build_command("resume_deploy", "cde-2026", str(ws),
                               {"from_phase": 7, "force_from_phase": True})
    assert cmd[cmd.index("--from-phase") + 1] == "7" and "--force-from-phase" in cmd


def test_redeploy_teams_is_a_selector_not_a_count():
    # A redeploy's `teams` picks boxes; the API's convenience default of 2 became
    # `--teams 2` and refused a one-team range (live: snap-trial, 2026-11-13).
    cmd = build_command("redeploy", "c", "/ws", {"mode": "prepared", "teams": "1"})
    assert cmd[cmd.index("--teams") + 1] == "1"
    plain = build_command("redeploy", "c", "/ws", {"mode": "prepared"})
    assert "--teams" not in plain


def test_only_deploying_actions_take_a_team_count():
    from dashboard import app
    assert "redeploy" not in app.count_actions()
    assert "start" not in app.count_actions()
    assert "verify" not in app.count_actions()
    assert {"deploy", "plan", "scrim"} <= set(app.count_actions())


def test_deploy_advanced_flags_and_empty_string_guard():
    cmd = build_command("deploy", "cde-2026", "/ws", {
        "teams": 2,
        "engine_node": "",
        "team_node": "",
        "auto_block": True,
        "replant_goldens": True,
        "from_phase": 3,
        "force_from_phase": True,
    })
    assert "--engine-node" not in cmd
    assert "--team-node" not in cmd
    assert "--auto-block" in cmd
    assert "--replant-goldens" in cmd
    assert cmd[cmd.index("--from-phase") + 1] == "3"
    assert "--force-from-phase" in cmd


def test_driver_env_forwards_portal_open_and_thin_headroom(tmp_path, monkeypatch):
    from dashboard import config
    from dashboard.runner import RunManager

    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    mgr = RunManager(store=None, bus=None)
    env = mgr._driver_env({"portal_open": True, "thin_headroom": "0.35"})
    assert env["TEZ_PORTAL_OPEN"] == "1"
    assert env["TEZ_THIN_HEADROOM"] == "0.35"
    env_closed = mgr._driver_env({"portal_open": False})
    assert env_closed["TEZ_PORTAL_OPEN"] == "0"

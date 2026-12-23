"""Run execution: engine worktrees, driver processes, and stage-event tracking.

One thread per run. The engine stays standalone: a run gets a disposable worktree plus a
workspace comp dir, and the driver is the same CLI a human would type. Stage progress is
observed, never parsed out of the driver's stdout: the estate document's `last_phase` for
deploys (via `dashboard.estate`, which mirrors the engine's `estate.state.load_flat`), the
scrim harness's run.json phases otherwise."""

import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
import importlib.util
from pathlib import Path

from dashboard import config, estate, evidence, nodes, ranges, workspaces
from dashboard.comps_api import COMP_ID_RE
from dashboard.events import _redact_cmd
from dashboard.store import RunIdCollision

log = logging.getLogger(__name__)

# A run pins a tezcatlipoca branch, tag or SHA. Restrictive on purpose: the ref reaches git
# through `worktree add` as a positional arg, so a leading `-` would parse as a git option
# (F-206: the MCP submit_run path reached submit() with no validation at all). Same pattern
# as app.py's _ENGINE_REF_RE — defined here rather than imported to avoid a circular import
# (app.py imports runner.py).
_ENGINE_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$")


def _checked_engine_ref(ref):
    """Refuse anything that is not branch/tag/SHA-shaped; empty means the service default.

    Validated at the TOP of RunManager.submit() so ALL callers — REST, MCP, internal
    auto-reclaim — are protected, not just the REST path that pre-validates in app.py.
    """
    ref = (ref or "").strip()
    if not ref:
        return ""
    if (not _ENGINE_REF_RE.match(ref) or ".." in ref or "//" in ref
            or ref.endswith(("/", ".")) or ref.endswith(".lock") or "@{" in ref):
        raise RunRefused(
            f"invalid engine_ref {ref!r}: must be a branch, tag or SHA — letters, digits, "
            f"'.', '_', '/' and '-', not starting with '-' or '.', no '..', '//', '@{{'")
    return ref

# Flags that decide WHICH workspace/host/identity a driver acts on. `extra_args` is appended
# AFTER the driver's own flags and argparse keeps the LAST value, so a caller embedding one of
# these could drive (or destroy) another range past every queue guard — the run record would
# still name the guarded workspace (F-069). Production uses `extra_args` for harness knobs
# (`--red-storage`, `--red-mode`), so the flags themselves are refused rather than the field.
RUNNER_OWNED_FLAGS = frozenset({"--comp-dir", "--engine-ip", "--teams", "--scoring-vmid",
                                "--team-identifiers", "--nodes", "--platform"})

PHASE_NAMES = {
    1: "cleanup", 2: "engine_template", 3: "prepare_engine", 4: "golden_set",
    5: "firewall_bootstrap", 6: "repair_sweep", 7: "domains_and_final", 8: "seed",
}
FAIL_FAST_ACTIONS = ("deploy", "plan", "scrim")
# The one action with boundaries to hold at: verify/destroy/redeploy report a single stage,
# and a parked scrim would freeze its harness while red, blue and the clock keep running.
PAUSABLE_ACTIONS = ("deploy",)
# Actions whose driver reports no engine phase: they get ONE stage event, not the range's
# stale deploy phases (a 6-second teardown used to re-emit phase 1/8..8/8 in one second).
SINGLE_STEP_STAGES = {"verify": "verify", "destroy": "teardown", "redeploy": "redeploy",
                      "start": "competition start", "freeze": "competition freeze",
                      "resume": "competition resume", "end": "competition end",
                      "delete_team": "team removal"}
# Actions that act on the workspace an earlier run built (ownership and the estate document
# — which carries the run id, the secrets and the VM inventory — live there) instead of
# seeding their own.
# A deploy that failed mid-pipeline could only be destroyed and rebuilt: --from-phase was
# plumbed but unreachable, because `deploy` seeds a fresh workspace (no estate document, so
# the driver refused). resume_deploy acts on the owning workspace like a RANGE_ACTION.
RESUME_ACTIONS = ("resume_deploy",)
RANGE_ACTIONS = ("verify", "destroy", "redeploy", "start", "freeze", "resume", "end",
                 "delete_team")
# Actions that drive the competition itself. They have nothing to drive while a deploy on the
# same workspace is still building it (the engine can already answer /api/engine before the
# later phases seed teams and bring the portal up), and submitting one used to cancel the
# deploy through the live-run cleanup that only destroy should do.
LIFECYCLE_ACTIONS = ("start", "freeze", "resume", "end")
# Range actions that need a settled engine. Refused while a deploy is in flight: verify reads
# a half-built document, redeploy resets VMs the deploy is still creating, delete_team removes
# a team the deploy has not seeded yet. Destroy is exempt deliberately — it cancels the deploy
# that owns the workspace.
SETTLED_RANGE_ACTIONS = LIFECYCLE_ACTIONS + ("verify", "redeploy", "delete_team")

# Third-party packages the engine drivers import in-process. The service's own interpreter IS
# the drivers' interpreter, so a venv that predates a dependency fails deep inside a deploy
# (ModuleNotFoundError: toml, at phase 2, after minutes of work) instead of at submit —
# checked here so a stale venv costs a refusal, not a run.
DRIVER_DEPS = ("toml", "requests", "urllib3", "yaml", "dotenv", "PIL", "cryptography",
               "websocket", "paramiko", "mysql.connector", "google.protobuf", "grpc")


def artifacts_root(run):
    """Where a run's test folders live: the workspace it acted on.

    A destroy run acts on a PRIOR run's workspace (see _destroy_target), so its own run dir
    holds no evidence — resolving through here keeps `get_artifacts` honest for both.

    A6: when the workspace is gone (destroy deleted it, retention pruned the run dir),
    fall back to the flush copy the engine wrote to `run_dir/evidence/` BEFORE the
    wrecking ball — the tree a reader expects, from the location that outlives it.
    """
    params = run.get("params") if isinstance(run.get("params"), dict) else {}
    ws = params.get("_destroy_comp_dir") or (Path(run["run_dir"]) / "comp")
    root = Path(ws) / ".automated-tests"
    if root.is_dir():
        return root
    flushed = Path(run["run_dir"]) / "evidence"
    return flushed if flushed.is_dir() else root


class RunRefused(Exception):
    pass

def scrim_lock_holder(workspace):
    """The scrim holding this range's flock, or None. The engine owns the file; we read it.

    A manually-run scrim holds this lock and leaves no run record, so the queue's own
    live-run check cannot see it — a destroy submitted from another session erased a
    range mid-event (run-f44496fd). The engine's teardown refuses too; this makes the
    refusal arrive before a run exists.
    """
    import fcntl
    slug = re.sub(r"[^A-Za-z0-9._-]", "_", str(Path(workspace).resolve()))
    path = Path.home() / ".tezcatlipoca" / "locks" / f"scrim-{slug}.lock"
    if not path.exists():
        return None
    with path.open("a+") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.seek(0)
            text = (fh.read() or "").strip()
            try:
                return json.loads(text) if text else {"pid": "?"}
            except ValueError:
                return {"pid": text or "?"}
        fcntl.flock(fh, fcntl.LOCK_UN)
    return None



def missing_driver_deps(spec=importlib.util.find_spec):
    """Third-party modules this interpreter cannot import but the drivers need."""
    missing = []
    for name in DRIVER_DEPS:
        try:
            if spec(name) is None:
                missing.append(name)
        except (ImportError, ValueError):
            missing.append(name)
    return missing


def valid_comp_id(comp_id):
    """A competition name is ONE path component under the competitions checkout."""
    return bool(COMP_ID_RE.match(str(comp_id or "")))


def _checked_extra_args(params):
    """The caller's extra driver flags, refusing any that the queue itself owns."""
    raw = (params or {}).get("extra_args") or []
    extra = raw.split() if isinstance(raw, str) else [str(a) for a in raw]
    for arg in extra:
        flag = arg.split("=", 1)[0]
        # argparse accepts unambiguous long-option prefixes (`--comp-d` means `--comp-dir`),
        # so an exact-name deny list is bypassable; refuse any prefix of an owned flag.
        owned = next((f for f in RUNNER_OWNED_FLAGS if f.startswith(flag)), None)
        if owned:
            raise RunRefused(
                f"extra_args may not set {flag} (the queue's {owned}): the queue owns it, "
                f"and a later duplicate would override the workspace/identity this run was "
                f"guarded for")
    return extra


def build_command(action, comp_id, ws, params, nodes_file=None):
    # The drivers an operator would type, with the workspace as the comp dir.
    py, ws = sys.executable, str(ws)
    extra = _checked_extra_args(params)
    if action in RESUME_ACTIONS:
        # The workspace's own document says how far it got and whether the range was meant to
        # stay held; a resume re-enters at the phase that failed rather than at the one that
        # completed, since a phase writes last_phase only once it finishes.
        flat = estate.load_flat(ws)
        phase = params.get("from_phase") or int(flat.get("last_phase") or 0) + 1
        cmd = [py, "create-competition.py", "--comp-dir", ws, "--competition", comp_id,
               "--from-phase", str(phase), "--yes"]
        if params.get("teams"):
            # Only a resume from a preflight-only failure needs this: every later phase
            # records the roster, and the driver reuses it.
            cmd += ["--teams", str(params["teams"])]
        if flat.get("hold_start"):
            cmd.append("--hold-start")
        # The identity knobs must ride a resume too (run-ffc3e740: without them the
        # plan derived default slots and the collision preflight refused OUR OWN
        # live range back). The state doc records the roster, but template/golden
        # slots are still computed from these flags before readback happens.
        for flag, key in (("--scoring-vmid", "scoring_vmid"),
                          ("--team-identifiers", "team_identifiers"),
                          ("--engine-mgmt-ip", "engine_mgmt_ip"),
                          ("--engine-node", "engine_node"),
                          ("--team-node", "team_node")):
            if params.get(key):
                cmd += [flag, str(params[key])]
        if params.get("force_from_phase"):
            # The cursor can lie when an earlier refused resume preflight zeroed it
            # (run-5069a3bd lineage); force says: the phase reality, not the cursor.
            cmd.append("--force-from-phase")
    elif action in ("deploy", "plan"):
        cmd = [py, "create-competition.py", "--comp-dir", ws, "--competition", comp_id,
               "--teams", str(params.get("teams") or 2), "--yes"]
        if nodes_file:
            cmd += ["--nodes", str(nodes_file)]
        # One range, one platform: the engine records it in the state document, so every
        # later action (verify, destroy, scrim) follows the run's own record.
        platform = str(params.get("platform") or nodes.PROXMOX)
        if platform not in nodes.KNOWN:
            raise RunRefused(f"unknown platform {platform!r} (known: {', '.join(nodes.KNOWN)})")
        if platform != nodes.PROXMOX:
            cmd += ["--platform", platform]
        for flag, key in (("--scoring-vmid", "scoring_vmid"),
                          ("--team-identifiers", "team_identifiers"),
                          ("--engine-mgmt-ip", "engine_mgmt_ip"),
                          ("--engine-node", "engine_node"),
                          ("--team-node", "team_node"), ("--from-phase", "from_phase")):
            if params.get(key) not in (None, ""):
                cmd += [flag, str(params[key])]
        if params.get("auto_block"):
            cmd.append("--auto-block")
        if params.get("replant_goldens"):
            cmd.append("--replant-goldens")
        if params.get("force_from_phase") and params.get("from_phase") not in (None, ""):
            cmd.append("--force-from-phase")
        if action == "plan":
            cmd.append("--plan-only")
        # Deploy and start are separate steps: the default ends the deploy with the
        # competition NOT started (engine paused, clock unstarted, injects deferred);
        # start_after_deploy buys the old one-shot behavior back.
        if not params.get("start_after_deploy"):
            cmd.append("--hold-start")
    elif action in ("start", "freeze", "resume", "end"):
        cmd = [py, "competition-ops.py", action, "--comp-dir", ws]
    elif action == "delete_team":
        if not params.get("team"):
            raise RunRefused("delete_team needs params.team (the team's key, e.g. team2)")
        cmd = [py, "destroy-competition.py", "--comp-dir", ws,
               "--team", str(params["team"]), "--yes"]
    elif action == "verify":
        cmd = [py, "verify-competition.py", ws]
    elif action == "destroy":
        cmd = [py, "destroy-competition.py", "--comp-dir", ws, "--yes"]
        for flag in ("--teams-only", "--keep-red", "--end-of-competition"):
            if params.get(flag.lstrip("-").replace("-", "_")):
                cmd.append(flag)
    elif action == "redeploy":
        cmd = [py, "redeploy-competition.py", "--comp-dir", ws, "--yes",
               "--mode", str(params.get("mode") or "reset")]
        if params.get("boxes"):
            cmd += ["--boxes", str(params["boxes"])]
        if params.get("teams"):
            cmd += ["--teams", str(params["teams"])]
    elif action == "scrim":
        cmd = [py, "run-agent-scrim.py", "--competition", comp_id, "--comp-dir", ws,
               "--teams", str(params.get("teams") or 2),
               "--duration-min", str(params.get("duration_min") or 90)]
        if nodes_file:
            cmd += ["--nodes", str(nodes_file)]
        for flag in ("--new", "--from-template", "--red-vmid", "--red-ip", "--red-model",
                     "--blue-model", "--llm-base-url", "--blue-base-url", "--keep-range",
                     "--blue2-base-url", "--blue2-model", "--blue-concurrency",
                     "--blue-watchdog", "--skip-deploy", "--resume-event", "--cycle-timeout",
                     "--scoring-vmid", "--team-identifiers", "--engine-mgmt-ip"):
            val = params.get(flag.lstrip("-").replace("-", "_"))
            if val is True:
                cmd.append(flag)
            elif val not in (None, False):
                cmd += [flag, str(val)]
    else:
        raise RunRefused(f"unknown action {action!r}")
    return cmd + extra


def _fetch_origin(engine_repo, attempts=3):
    """GitHub resets the odd connection; a transient reset must not refuse a run that can
    still name the commit it will execute (live: three RunRefusals in one evening)."""
    fetch = None
    for attempt in range(attempts):
        fetch = subprocess.run(["git", "-C", str(engine_repo), "fetch", "origin", "--quiet"],
                               capture_output=True, text=True)
        if fetch.returncode == 0:
            return fetch
        if attempt < attempts - 1:
            time.sleep(2 * (attempt + 1))
    return fetch


class RunManager:
    def __init__(self, store, bus):
        self.store, self.bus = store, bus
        self.data = config.data_dir()
        self.runs_dir = self.data / "runs"
        self.engine_repo = self.data / "engine"
        self.comps_repo = self.data / "competitions"
        self._procs = {}  # run_id -> Popen
        self._lock = threading.Lock()
        # Serializes the lifecycle check with its run insert: two simultaneous Starts both
        # read "no lifecycle operation" and both created a row.
        self._submit_lock = threading.Lock()
        # How long a SIGKILLed orphan driver gets to disappear before its reclaim is left to
        # a human: a driver that survives still holds the workspace the reclaim would rewrite.
        self.orphan_kill_grace = 5.0

    # ---- startup reconciliation ----

    def reconcile_orphans(self):
        """Fail every non-terminal run this lifetime holds no process for.

        A restart loses every Popen, and `cancel` refuses a run it never spawned, so a row
        left `queued`/`running` by a dead worker is unmanageable forever — and a `queued`
        row is what makes its range board as `building` (2026-10-15 run-31072cb0, stuck six
        hours; its worker died unpacking a None record before the try block).

        Reconciling a row is an ACTION with consequences (a killed driver, a released
        worktree, a reclaim destroy), so the intent is written to the row before it is taken
        (`reclaim_state="pending"`) and this method resumes intents a previous crash left
        behind: a second crash in the window used to lose the reclaim and its terminal event
        forever (F-096).
        """
        with self._lock:
            live = set(self._procs)
        orphans = [r for r in self.store.list_runs()
                   if r["state"] in ranges.IN_FLIGHT and r["id"] not in live]
        for run in orphans:
            run_id = run["id"]
            pgid = run.get("pgid") or run.get("pid")
            settled = self._terminate_orphan(pgid)
            error = "orphaned: no worker after service restart"
            fields = {"state": "failed", "ended_at": time.time()}
            if settled:
                if pgid:
                    fields["terminated_pid"] = pgid
                if self._owns_workspace(run, "failed"):
                    # The intent, persisted BEFORE the reclaim acts: the next start finishes
                    # a reclaim this process dies before submitting.
                    fields["reclaim_state"] = "pending"
            else:
                error += (f"; driver process group {pgid} survived SIGKILL after the grace "
                          f"period — the reclaim is left for manual intervention")
                fields["reclaim_state"] = "manual"
            fields["error"] = error
            self.store.update_run(run_id, **fields)
            self._append_run_log(run, f"failed: {error}")
            # The orphan's worker never reached its `finally`: scrub the log the driver wrote
            # (the banner class, F-056) and release the engine worktree whose .env copy holds
            # the estate token (F-070).
            self._scrub_run_log(run)
            self._release_orphan_worktree(run)
            self._emit(run_id, "state", data={"state": "failed", "orphaned": True,
                                               "error": error})
            log.warning("closed orphaned run %s (%s/%s): %s", run_id, run["comp_id"],
                        run["action"], error)
        # A restart used to close the row and leave a fully live estate behind: run-425e6b8d
        # was orphaned at 19:56 with engine, 8 team boxes and red01 up, and five later scrims
        # adopted that range. Reclaim only what the orphan itself built.
        # A teardown killed between tiers leaves the range half destroyed and nothing re-runs it
        # (live 2026-12-07: two destroys died with the service and the ranges sat until the next
        # day). A destroy is idempotent and journal-resumable, so re-submit the same one. This
        # runs BEFORE the reclaim intents so a reclaim whose destroy already exists (a crash
        # after `submit` but before the journal update) adopts it instead of tearing down twice.
        for run in orphans:
            if run.get("action") == "destroy":
                self._requeue_teardown(run)
        # Every pending intent is resumed here — the ones just written and the ones a crashed
        # start left.
        for run in self.store.list_runs():
            if run.get("reclaim_state") != "pending":
                continue
            ws = Path(run["run_dir"]) / "comp" if run.get("run_dir") else None
            # A crash after `submit` but before the journal update leaves BOTH the pending
            # intent and the destroy run it submitted. Adopt that run: submitting a second
            # teardown would put two writers on one range.
            live = self._live_run_for(str(ws), ("destroy",)) if ws else None
            if live is not None:
                self.store.update_run(run["id"], reclaim_state="submitted",
                                      reclaim_run=live["id"])
                self._append_run_log(run, f"reclaim already submitted: {live['id']}")
                self._emit(run["id"], "lifecycle",
                           data={"state": "failed", "auto_reclaim_run": live["id"]})
                continue
            self._auto_reclaim(run, run.get("returncode"))
        return [run["id"] for run in orphans]

    def _terminate_orphan(self, pgid):
        """SIGKILL the orphan's recorded process group; False if it survives the grace.

        The driver is spawned with `start_new_session=True`, so its pid IS its process group
        id and `killpg` takes the whole driver tree down. Without this a restart leaves the
        old driver driving the range while the new lifetime submits a reclaim on the same
        workspace — two processes mutating one range with no lock between them (F-094).
        """
        try:
            pgid = int(pgid)
        except (TypeError, ValueError):
            return True
        # 0/1 are never a driver: killpg(0) would signal this process's own group and
        # killpg(1) init. A corrupt record must cost a reclaim, not the host.
        if pgid <= 1:
            return True
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            return True
        except OSError as exc:
            log.warning("cannot SIGKILL orphan process group %s: %s", pgid, exc)
        deadline = time.monotonic() + self.orphan_kill_grace
        while True:
            try:
                os.kill(pgid, 0)
            except ProcessLookupError:
                return True
            except OSError:
                return False
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)

    def _release_orphan_worktree(self, run):
        """Release an orphaned worker's engine worktree — run scratch, not the range.

        `_run`'s finally does this for every run it finished; an orphaned worker never ran
        it, so the worktree (and the `engine/.env` copy carrying the estate token and the
        `proxmox` key) outlived the run that owned it (F-070). The secret copies go first even
        if the worktree removal fails: the token must not outlive the run.
        """
        run_dir = (run or {}).get("run_dir")
        if not run_dir or not Path(run_dir).is_dir():
            return
        worktree = Path(run_dir) / "engine"
        for secret in (worktree / ".env", worktree / "proxmox"):
            try:
                secret.unlink(missing_ok=True)
            except OSError as exc:
                log.warning("cannot remove %s from the orphaned worktree: %s", secret, exc)
        try:
            workspaces.release(Path(run_dir), self._range_retired(run))
        except Exception:
            log.exception("cannot release the worktree of orphaned run %s", run.get("id"))
        subprocess.run(["git", "-C", str(self.engine_repo), "worktree", "prune"],
                       capture_output=True)

    def reconcile_requests(self):
        """Resolve reset requests left `approved` by a crash, a restart or a fast run.

        A request is approved before its redeploy is submitted and linked, and the run's
        _finish is what normally resolves it. A crash in that window, or an orphaned run
        closed by reconcile_orphans, left `approved` with no writer: the team could not ask
        again and the dashboard offered no action. Resolve against the linked run's terminal
        state; an approved request with no run at all never got submitted.
        """
        resolved = []
        for req in self.store.list_requests():
            if req["status"] != "approved":
                continue
            run = self.store.get_run(req["approved_run"]) if req.get("approved_run") else None
            if run is None:
                outcome = "failed"
            elif run["state"] in ("succeeded", "failed", "cancelled"):
                outcome = "done" if run["state"] == "succeeded" else "failed"
            else:
                continue                     # still running: _finish will resolve it
            if self.store.resolve_request_if_approved(req["id"], outcome):
                resolved.append(req["id"])
                log.warning("resolved orphaned reset request %s as %s", req["id"], outcome)
        return resolved

    # ---- repo checkouts ----

    def ensure_repos(self):
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.runs_dir, 0o700)
        for repo, url, label in ((self.engine_repo, config.engine_repo_url(), "engine"),
                                 (self.comps_repo, config.competitions_repo_url(),
                                  "competitions")):
            if (repo / ".git").exists():
                continue
            proc = subprocess.run(["git", "clone", url, str(repo)],
                                  capture_output=True, text=True)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or "").strip()[-300:]
                log.error("cannot clone %s repo %s: %s", label, url, detail)
                raise RunRefused(f"cannot clone the {label} repo from {url}: {detail}")
            log.info("cloned %s repo into %s", label, repo)

    def refresh_comps(self):
        """Pull the definitions repo; return the failure text (empty on success).

        A stale checkout is usable, so the failure stays non-fatal — but it must reach the
        caller: a competition added upstream then reads as "missing", and a warning nobody
        reads was the only trace (live 2026-11-29: six weeks of stale definitions, a dirty
        checkout refusing every ff-only pull)."""
        proc = subprocess.run(["git", "-C", str(self.comps_repo), "pull", "--ff-only"],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[-300:]
            log.warning("cannot refresh competitions repo: %s", detail)
            return detail
        return ""

    # ---- lifecycle ----

    def _new_run_dir(self):
        """A fresh run id and its prepared directory (F-224: 64 bits of UUID4, not 32).

        The caller retries with a new id when the store signals a primary-key collision
        (RunIdCollision), so the id generation lives here rather than inline in submit().
        """
        run_id = "run-" + uuid.uuid4().hex[:16]
        run_dir = self.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        # The run log holds the driver's deploy banner; the dir holds the whole run's debris.
        os.chmod(run_dir, 0o700)
        (run_dir / "run.log").touch(exist_ok=True)
        os.chmod(run_dir / "run.log", 0o600)
        return run_id, run_dir

    def submit(self, comp_id, action, engine_ref=None, params=None):
        # F-206: validate engine_ref HERE, at the top, so every caller — REST, MCP
        # submit_run, internal auto-reclaim — is protected. The REST path pre-validates in
        # app.py, but the MCP tool called submit() directly with no validation, and a ref
        # like `--upload-pack=evil` reached `git worktree add` as a positional arg.
        engine_ref = _checked_engine_ref(engine_ref)
        # A competition name is joined onto the competitions checkout and onto run paths: a
        # separator or `..` reaches OUTSIDE the checkout at submit (seed, COMPFILE read) while
        # the run record still names the submitted competition (F-069).
        if not valid_comp_id(comp_id):
            raise RunRefused(f"invalid competition id {comp_id!r}: a competition name is one "
                             f"path component under the competitions checkout")
        params = dict(params or {})
        # Internal workspace targeting is manager-owned, not a caller-supplied override.
        params.pop("_destroy_comp_dir", None)
        # Runner-owned driver flags are refused before any work: the same check guards the
        # command built later, but a refusal here costs no fetch/worktree and reaches the client.
        _checked_extra_args(params)
        # No ref named -> the service's pinned default (config.default_engine_ref): v0.3.0
        # is the estate release, and a worktree cut at an older revision reads a state
        # shape this service no longer projects.
        engine_ref = (engine_ref or "").strip() or config.default_engine_ref()
        # Only deploy/plan/scrim take a team COUNT; a redeploy's `teams` is a selector
        # ("team2", "2" or the subnet identifier "102"), so int() there would 500.
        if params.get("teams") and (action in ("deploy", "plan", "scrim")
                                     or action in RESUME_ACTIONS):
            try:
                params["teams"] = int(params["teams"])
            except (TypeError, ValueError) as exc:
                raise RunRefused(f"teams must be a number for a {action}: "
                                 f"{params['teams']!r}") from exc
        # One range, one platform (recorded by the engine in its state document); a gcp
        # run gets its zone from the catalog entry, so a node selection is meaningless.
        platform = str(params.get("platform") or nodes.PROXMOX)
        if platform not in nodes.KNOWN:
            raise RunRefused(f"unknown platform {platform!r} (known: {', '.join(nodes.KNOWN)})")
        if platform == nodes.GCP and params.get("nodes"):
            raise RunRefused("a gcp run takes no node selection — its zone comes from the "
                             "gcp catalog entry")
        self.ensure_repos()
        stale = self.refresh_comps()
        comp_src = self.comps_repo / comp_id
        if not (comp_src / "Compfile").exists():
            raise RunRefused(f"no such competition: {comp_id}" + (
                f" — the definitions checkout did not refresh: {stale}" if stale else ""))
        # A deploy/plan seeds a NEW workspace under its own run dir; letting comp_dir point
        # it at an existing range made the deploy write into that range (and mint its portal
        # token for the wrong path). comp_dir belongs to actions on an existing range.
        if action in ("deploy", "plan") and params.get("comp_dir"):
            raise RunRefused(
                f"{action} builds a new workspace — comp_dir is only for actions on an "
                f"existing range")
        selected = [str(x) for x in (params.get("nodes") or [])]
        if selected:
            try:
                nodes.run_list(nodes.load(), selected)
            except ValueError as e:
                raise RunRefused(f"node list refused: {e}") from e
        missing = missing_driver_deps()
        if missing:
            raise RunRefused(
                f"the service interpreter ({sys.executable}) cannot import "
                f"{', '.join(missing)} — the engine drivers run under it, so a run would die "
                "inside the deploy. Install the service's requirements in its venv "
                "(.venv/bin/pip install -r requirements.txt) and submit again.")
        # F-224: 32 bits of UUID4 collided at ~78k runs (birthday paradox), and the
        # mkdir(exist_ok=True) silently reused the existing dir while the store's plain
        # INSERT raised an unhandled IntegrityError. 64 bits puts the collision probability
        # beyond any realistic run count; the store still signals a collision (RunIdCollision)
        # and the create loop below retries with a fresh id.
        run_id, run_dir = self._new_run_dir()
        # A scrim normally DEPLOYS its own range, so it seeds its own workspace — but
        # --skip-deploy/--resume-event run against the range an earlier deploy built, whose
        # secrets (teams.json) and ownership live in THAT workspace: seeding a fresh one made
        # the harness die immediately on a missing teams.json (live 2026-10-15, run-63fb7e14).
        resume_scope = action == "scrim" and (params.get("skip_deploy")
                                              or params.get("resume_event"))
        if action in RANGE_ACTIONS + RESUME_ACTIONS or resume_scope \
                or params.get("comp_dir"):
            # These act on the workspace that HOLDS the range: ownership (which VMs may be
            # touched) and the estate state document (run id, secrets, VM inventory) live in
            # the workspace a PRIOR run built, and a freshly seeded one has none — the
            # teardown refused ("carries no run id, so ownership cannot be proven"), the
            # verify had nothing to read, and the queue could never clean up or verify what
            # it deployed (2026-10-14). Resolve it at submit so a hopeless run is refused
            # before a run record exists.
            target = self._range_workspace(comp_id, params, action)
            if target is None:
                raise RunRefused(
                    f"nothing to {action} for {comp_id}: no run workspace with an estate "
                    f"run id exists under {self.runs_dir} (a range deployed by hand is "
                    f"{action}d from its own comp dir)")
            params["_destroy_comp_dir"] = str(target)
            if not params.get("platform"):
                recorded = estate.load_flat(target).get("platform")
                if recorded in nodes.KNOWN:
                    params["platform"] = recorded
            if params.get("platform") == nodes.GCP and selected:
                raise RunRefused("a gcp run takes no node selection — its zone comes from the "
                                 "gcp catalog entry")
            if params.get("comp_dir"):
                params["comp_dir"] = str(target)
            self._validate_action_params(action, params, target)
            if action == "destroy":
                holder = scrim_lock_holder(target)
                if holder:
                    raise RunRefused(
                        f"a scrim is running on this range (pid {holder.get('pid')}, "
                        f"since {holder.get('started') or '?'}) — it owns red01 and the "
                        f"fire-test target, so the range cannot be torn down until it "
                        f"finishes or is cancelled")
            # A scrim measures a range; a redeploy/verify/delete_team rewrites it. The
            # engine's lock only serialises scrim-vs-scrim, so a redeploy rolled boxes to
            # `succeeded rc=0` at 04:49:47 while the lock holder was mid-scrim on the same
            # workspace (run-ffc3e740 lineage). The queue owns this knowledge, so refuse it
            # here rather than trusting the engine to notice.
            RANGE_WRITERS = ("redeploy", "verify", "delete_team", "start", "freeze",
                             "resume", "end")
            if action == "scrim":
                moving = self._live_run_for(target, RANGE_WRITERS)
                if moving is not None:
                    raise RunRefused(
                        f"{moving['id']} is running a {moving['action']} on this range — a "
                        f"scrim cannot start while the range is moving under it")
            elif action in RANGE_WRITERS and action != "start":
                # `start` has its own, more specific refusal below (the scrim harness starts
                # the competition itself), so this generic wording must not shadow it.
                live_scrim = self._live_run_for(target, ("scrim",))
                if live_scrim is not None:
                    raise RunRefused(
                        f"{live_scrim['id']} is running a scrim on this range — a "
                        f"{action} would rewrite the range the scrim is measuring")
                if action in ("redeploy", "verify", "delete_team"):
                    # F-207: the scrim-only check above let two verifies (or a verify and a
                    # redeploy) BOTH queue on one workspace — each rewrites the range the
                    # other is reading/writing. Refuse when a fellow range-writer is in
                    # flight, not just a scrim. The check is repeated under _submit_lock
                    # just before the row is created (see below) to close the TOCTOU window.
                    live_writer = self._live_run_for(
                        target, ("redeploy", "verify", "delete_team"))
                    if live_writer is not None:
                        raise RunRefused(
                            f"{live_writer['id']} is running a {live_writer['action']} on "
                            f"this range — a second {action} would rewrite the range under it")
            # The UI hides lifecycle controls on a failed/incomplete range (`torn`), but the
            # API and MCP reach the same workspace. The engine may answer from a leftover VM;
            # the range has no infrastructure the lifecycle can drive.
            if action in LIFECYCLE_ACTIONS:
                rng = next((r for r in ranges.build_ranges(self.store)
                            if r["key"] == str(target)), None)
                if rng and rng["state"] in ("failed", "teardown_failed"):
                    raise RunRefused(
                        f"range {rng['deploy_run_id']} is {rng['state']} — retry its teardown "
                        f"before driving the competition")
            if action in SETTLED_RANGE_ACTIONS:
                live_deploy = self._live_deploy_for(target)
                if live_deploy is not None:
                    raise RunRefused(
                        f"{live_deploy['id']} is still deploying this range — the engine is "
                        f"not ready to {action} it until that deploy finishes")
            # Starting the clock in the middle of a box reset or a verify would score a range
            # that is still moving under it. Pause/resume/end remain available: stopping is
            # always safe, and an operator may need it while a recovery run is in flight.
            if action == "start":
                flat = estate.load_flat(target)
                if flat.get("started") and not params.get("force_start"):
                    # Four starts on one range in 54 minutes (2026-11-13) moved T0 three
                    # times and made every score computed across that window meaningless.
                    raise RunRefused(
                        "the competition clock already started (the estate document records "
                        "run.started=true) — freeze or end it, or pass force_start to "
                        "re-anchor T0 deliberately")
                live_range_op = self._live_run_for(target, ("redeploy", "verify", "delete_team"))
                if live_range_op is not None:
                    raise RunRefused(
                        f"{live_range_op['id']} is still running a "
                        f"{live_range_op['action']} on this range — the competition cannot "
                        f"start until it finishes")
                # A scrim starts the competition itself; during its deploy phase the engine
                # can already answer "ready", and a manual start would race the harness.
                live_scrim = self._live_run_for(target, ("scrim",))
                if live_scrim is not None:
                    raise RunRefused(
                        f"{live_scrim['id']} is running a scrim on this range — the scrim "
                        f"harness starts the competition itself")
            # A teardown is removing the very VMs these actions need. Let it finish; only a
            # second destroy (a deliberate retry) may overlap it.
            if action != "destroy":
                live_destroy = self._live_run_for(target, ("destroy",))
                if live_destroy is not None:
                    raise RunRefused(
                        f"{live_destroy['id']} is tearing this range down — "
                        f"nothing else can run against it until that finishes")
            # Two lifecycle operations on one workspace race each other (the second start
            # used to queue behind the first and drive a competition that was already
            # started). One at a time is enough: the engine is not polling us for feeds.
            # The check is repeated under the submit lock just before the row is created.
            # A destroy tears the range down under the deploy that owns it; the deploy then
            # hangs on a dead box and keeps the engine lock (live: run-084bf18b was refused
            # while the destroyed run's create-competition still held the lock, pid orphaned).
            # Every other action must leave that deploy alone: cancelling it was how a
            # "start" submitted during a deploy killed the deploy. Cancel the RESOLVED
            # workspace, not params["comp_dir"]: a destroy submitted without an explicit
            # comp_dir (the API, MCP, the run page) used to pass None and cancel nothing.
            if action == "destroy":
                self._cancel_live_runs_for_comp_dir(target)
        # F-207/F-224: the check-then-act window. Every live-run guard above reads the
        # store BEFORE this lock is held, so two simultaneous submits could both read "no
        # live run" and both create a row. The lock now covers ALL actions (not just
        # lifecycle), serializing the FINAL guard with the insert so exactly one submit
        # wins. It is a plain threading.Lock held only across a store read + insert — no
        # code path calls submit() while holding it, so it cannot deadlock. The create is
        # wrapped in a retry loop for the (now rare) run-id collision (F-224).
        with self._submit_lock:
            if action in LIFECYCLE_ACTIONS:
                live_lifecycle = self._live_run_for(params.get("_destroy_comp_dir"),
                                                    LIFECYCLE_ACTIONS)
                if live_lifecycle is not None:
                    raise RunRefused(
                        f"{live_lifecycle['id']} is already running the competition "
                        f"{live_lifecycle['action']} — wait for it to finish")
            elif action in ("redeploy", "verify", "delete_team"):
                # Re-check the range-writer guard under the lock: the same check above ran
                # before the lock was held, and two verifies submitted together both passed
                # it (F-207).
                live_writer = self._live_run_for(params.get("_destroy_comp_dir"),
                                                 ("redeploy", "verify", "delete_team"))
                if live_writer is not None:
                    raise RunRefused(
                        f"{live_writer['id']} is running a {live_writer['action']} on this "
                        f"range — a second {action} would rewrite the range under it")
            for _attempt in range(5):
                try:
                    record = self.store.create_run(run_id, comp_id, action, engine_ref,
                                                   params, run_dir, run_dir / "run.log")
                    break
                except RunIdCollision:
                    # F-224: the id collided with an existing row. Drop the dir we just
                    # prepared and retry with a fresh id.
                    shutil.rmtree(run_dir, ignore_errors=True)
                    run_id, run_dir = self._new_run_dir()
            else:
                raise RunRefused("could not allocate a unique run id after 5 attempts")
        if action == "deploy":
            # A deployed portal needs a channel back to THIS dashboard (the reset-request
            # sync): a per-range token minted once per range, keyed on the workspace the
            # deploy is about to build. The URL rides the service env (TEZ_PUBLIC_URL) —
            # unset it and portals deploy without the channel.
            self.store.mint_range_token(str(run_dir / "comp"), comp_id)
        self._emit(run_id, "lifecycle", data={"state": "queued", "action": action})
        try:
            threading.Thread(target=self._run, args=(record, comp_src, engine_ref),
                             daemon=True, name=f"run:{run_id}").start()
        except Exception as exc:  # a queued row with no worker is unmanageable forever
            self._finish(run_id, None, error=f"worker did not start: {exc}")
            raise RunRefused(f"run {run_id} could not start: {exc}") from exc
        log.info("queued %s %s/%s at %s (workspace=%s)", run_id, comp_id, action,
                 engine_ref, record["params"].get("_destroy_comp_dir")
                 or record["params"].get("comp_dir") or run_dir / "comp")
        return record

    def _range_workspace(self, comp_id, params, action):
        """The workspace holding this competition's range: an explicit `comp_dir`, else the
        workspace that RECORDS a deployed range of this competition (the store is the ledger of
        which run dirs belong to which competition — matching by workspace name would let one
        competition's run reach another's range).

        Candidates rank by whether their document records an inventory (a range that exists),
        never by run-dir recency alone: a run that died before building one leaves a seeded
        document carrying a run id, and letting that stub win made every later range action
        target a workspace with nothing in it (live 2026-10-15, the refused run-791e0f7b stubbed
        over run-ab512e1b). Two candidates at the winning rank mean the workspace that owns the
        range is genuinely ambiguous, and picking one would act on the wrong VMs, so that is
        refused naming both.

        A retired candidate is skipped so a re-run teardown cannot be queued against a range
        that is already gone; teardown is idempotent, so a range whose teardown merely FAILED
        stays resolvable and retryable. The one exception is a full destroy against a retired
        range that still records only kept templates: `--teams-only` retires the range and
        leaves this competition's engine template + goldens for its next run, and a full
        teardown is the only path that reclaims them (2026-10-15). That exception is
        destroy-only; everything else still refuses.
        """
        explicit = (params or {}).get("comp_dir")
        by_key = {r["key"]: r for r in ranges.build_ranges(self.store)}
        if explicit:
            ws = Path(explicit).resolve()
            rng = by_key.get(str(ws))
            # Check every record, not just the group's newest comp_id: an old malformed
            # cross-comp follow-up must not grant access to the original range.
            if rng is None or any(run["comp_id"] != comp_id for run in rng["runs"]):
                raise RunRefused(f"workspace {ws} does not belong to competition {comp_id}")
            # The same ownership proof the auto branch requires: a seeded stub with a
            # Compfile but no estate run id is not a deployed range, and an explicit path
            # used to be enough to drive competition-ops against it. Destroy is exempt: it
            # is the operation that cleans such a stub up.
            if action != "destroy" and not estate.load_flat(ws).get("run_id"):
                raise RunRefused(
                    f"workspace {ws} carries no estate run id — it is not a deployed range")
            if rng["state"] == "retired":
                if action == "destroy" and ranges.reclaimable_templates(rng["key"],
                                                                        rng["state"]):
                    return ws
                raise RunRefused(
                    f"the range in {rng['deploy_run_id']} was torn down by {rng['retired_by']} — "
                    f"nothing to {action} (a fresh deploy builds a new range)")
            return ws
        retired, reclaimable, candidates = [], [], []
        for run in self.store.list_runs(comp_id=comp_id):        # newest first
            ws = Path(run["run_dir"]) / "comp"
            if not (ws / "Compfile").exists():
                continue
            if not estate.load_flat(ws).get("run_id"):
                continue
            rng = by_key.get(str(ws.resolve()))
            if rng and rng["state"] == "retired":
                retired.append(rng)
                if action == "destroy" and ranges.reclaimable_templates(rng["key"],
                                                                        rng["state"]):
                    reclaimable.append((run["id"], ws))
                continue
            candidates.append((run["id"], ws))
        built = [(rid, ws) for rid, ws in candidates if estate.has_inventory(ws)]
        pool = built or candidates
        if len(pool) > 1:
            (a_id, a_ws), (b_id, b_ws) = pool[0], pool[1]
            raise RunRefused(
                f"{len(pool)} workspaces record a range for {comp_id} ({a_id} at {a_ws}, "
                f"{b_id} at {b_ws}) — name the one to {action} with comp_dir")
        if pool:
            return pool[0][1]
        if len(reclaimable) > 1:
            named = ", ".join(f"{rid} at {ws}" for rid, ws in reclaimable)
            raise RunRefused(
                f"{len(reclaimable)} retired workspaces still record kept templates for "
                f"{comp_id} ({named}) — name the one to destroy with comp_dir")
        if reclaimable:
            return reclaimable[0][1]
        if retired:
            rng = retired[0]
            raise RunRefused(
                f"the range in {rng['deploy_run_id']} was torn down by {rng['retired_by']} — "
                f"nothing to {action} (a fresh deploy builds a new range)")
        return None

    def _live_deploy_for(self, comp_dir):
        """The deploy still building this workspace, or None."""
        return self._live_run_for(comp_dir, ("deploy",))

    def _validate_action_params(self, action, params, ws):
        """Refuse params the action cannot honour, before a run row exists.

        Two failures in the review cost full runs for a flag: a resume carrying
        `--keep-templates` (a destroy-only flag) died in argparse with rc=2, and a redeploy
        asking for team `2` on a one-team competition was refused by the engine after the
        record existed. Both are cheaper to refuse here, with the owner.
        """
        if params.get("keep_templates") and action in RESUME_ACTIONS:
            raise RunRefused(
                "keep_templates is a destroy flag; a resume reuses the workspace's templates "
                "by design — drop it (create-competition.py has no such option)")
        if action in RESUME_ACTIONS and params.get("from_phase"):
            flat = estate.load_flat(ws)
            last = int(flat.get("last_phase") or 0)
            want = int(params["from_phase"])
            if want < last + 1 and not params.get("force_from_phase"):
                raise RunRefused(
                    f"from_phase {want} skips work the document says completed: it records "
                    f"phase {last} as the last one finished, so a resume enters at "
                    f"{last + 1}. Pass force_from_phase to skip ahead deliberately")
        if action == "redeploy" and params.get("teams"):
            flat = estate.load_flat(ws)
            roster = flat.get("teams") or {}
            selector = str(params["teams"])
            if roster and selector.isdigit() and int(selector) > len(roster):
                raise RunRefused(
                    f"this range has {len(roster)} team(s) ({', '.join(sorted(roster))}) — "
                    f"team {selector} does not exist; redeploy takes an existing team key, "
                    f"not a count")

    def _live_run_for(self, comp_dir, actions):
        """The newest in-flight run of `actions` on this workspace, or None.

        Read from the run records, not the process table: a deploy that has not been picked up
        by a worker yet is queued, and an operator reaching for another action in that window
        has the same race as one reaching for it during the build.
        """
        if not comp_dir:
            return None
        wanted = str(Path(comp_dir).resolve())
        for run in self.store.list_runs():          # newest first
            if run.get("action") in actions and run.get("state") in ranges.IN_FLIGHT \
                    and ranges.range_key(run) == wanted:
                return run
        return None

    def _cancel_live_runs_for_comp_dir(self, comp_dir):
        """Stop every live run on this workspace before its range is destroyed.

        Reads the run records, not only the process table: a deploy that is still queued or
        provisioning has no Popen yet, and cancelling only spawned processes let it continue
        into the teardown the destroy started (and then hold the engine lock it was meant to
        release). `cancel` records a request for that window; `_run` honours it.
        """
        if not comp_dir:
            return
        wanted = str(Path(comp_dir).resolve())
        for run in self.store.list_runs():          # newest first
            if run["state"] not in ranges.IN_FLIGHT or ranges.range_key(run) != wanted:
                continue
            try:
                self.cancel(run["id"])
                log.info("destroy of %s: cancelled %s on that workspace", comp_dir, run["id"])
            except RunRefused:
                pass

    def cancel(self, run_id):
        run = self.store.get_run(run_id)
        if run is None:
            raise RunRefused(f"no such run: {run_id}")
        with self._lock:
            proc = self._procs.get(run_id)
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            self._emit(run_id, "lifecycle", data={"state": "cancelling"})
            log.info("cancel requested for %s (pid %s)", run_id, proc.pid)
            return self.store.get_run(run_id)
        # The worker may still be provisioning (git fetch, worktree) before it spawns the
        # driver: the record already says queued/running but there is no process to signal.
        # Record the request; _run refuses to spawn, or kills the driver the moment it does.
        if run["state"] in ranges.IN_FLIGHT:
            if not self._cancel_requested(run_id):
                self._emit(run_id, "lifecycle", data={"state": "cancelling"})
            log.info("cancel requested for %s before its driver started", run_id)
            return self.store.get_run(run_id)
        raise RunRefused(f"run {run_id} is not running")

    def pause(self, run_id):
        """Ask this run's driver to hold at its next phase boundary (deploy_lib/pause.py).

        The request is a file in the run's OWN dir, never the shared workspace: a later run in
        the same comp dir must not inherit it."""
        run = self.store.get_run(run_id)
        if not run:
            raise RunRefused(f"no such run: {run_id}")
        if run["action"] not in PAUSABLE_ACTIONS:
            raise RunRefused(f"a {run['action']} run has no phase boundary to hold at")
        if run["state"] not in ("queued", "running", "pausing"):
            raise RunRefused(f"run {run_id} is {run['state']} — nothing to hold")
        run_dir = Path(run["run_dir"])
        if not self._pause_hook(run, run_dir):
            raise RunRefused(
                f"engine ref {run['engine_ref']} predates the boundary hook "
                f"(deploy_lib/pause.py) — the driver would ignore the request")
        if self._deploy_phase(run_dir / "comp") >= 8:
            raise RunRefused("the deploy is past its last phase — no boundary left to hold at")
        request = run_dir / "pause"
        if not request.exists():        # a second click is the same request, not a second event
            request.touch()
            # Conditional: a deploy can finish between the read above and this write. Writing
            # `pausing` over `succeeded` left a state with no worker in it, so the range
            # boarded as building forever and every lifecycle action was refused.
            if not self.store.update_run_if_state(run_id, ("queued", "running", "pausing"),
                                                  state="pausing"):
                request.unlink(missing_ok=True)
                raise RunRefused(f"run {run_id} finished before the pause request landed")
            self._emit(run_id, "lifecycle", stage="pause requested",
                       data={"state": "pausing"})
            log.info("pause requested for %s", run_id)
        return {"run": self.store.get_run(run_id),
                "detail": "holding at the end of the phase in progress"}

    def resume(self, run_id):
        """Withdraw the request: a pending one never lands, a landed one lets the driver go."""
        run = self.store.get_run(run_id)
        if not run:
            raise RunRefused(f"no such run: {run_id}")
        if run["state"] not in ("pausing", "paused"):
            raise RunRefused(f"run {run_id} is {run['state']} — nothing to resume")
        (Path(run["run_dir"]) / "pause").unlink(missing_ok=True)
        if run["state"] == "pausing":
            # The driver never reached a boundary, so no tracker will announce this one.
            # Conditional for the same reason as pause: a run that finished in this window
            # must not be resurrected into `running` (it would stay building forever).
            if not self.store.update_run_if_state(run_id, ("pausing",), state="running"):
                raise RunRefused(f"run {run_id} finished before it could be resumed")
            self._emit(run_id, "lifecycle", data={"state": "running", "resumed": True})
        else:
            # A parked driver clears its marker within the second; the stage tracker sees that
            # and announces the resume, so one transition keeps one writer.
            self._emit(run_id, "lifecycle", data={"state": "resume_requested"})
        log.info("resume requested for %s (was %s)", run_id, run["state"])
        return {"run": self.store.get_run(run_id), "detail": "resuming"}

    def _pause_hook(self, run, run_dir):
        """Whether the engine this run executes carries the boundary hook.

        A cut worktree answers for itself. Before that the ref has to be fetched first: the
        clone's last fetch is stale exactly when a click lands mid-provisioning, and a refusal
        on a stale fetch would reject a pause the fresh worktree would honor."""
        if (run_dir / "engine").is_dir():
            return (run_dir / "engine" / "deploy_lib" / "pause.py").exists()
        subprocess.run(["git", "-C", str(self.engine_repo), "fetch", "origin", "--quiet"],
                       capture_output=True)
        probe = subprocess.run(
            ["git", "-C", str(self.engine_repo), "cat-file", "-e",
             f"{self._resolve_ref(run['engine_ref'])}:deploy_lib/pause.py"], capture_output=True)
        return probe.returncode == 0

    def _driver_env(self, params=None, run_dir=None):
        """The environment a driver child gets.

        PATH carries the user-space tool dirs (opencode, sshpass). The ssh key path is forced
        ABSOLUTE to this service's own key file and exported as `TEZ_SSH_PRIVATE_KEY_PATH`:
        `estate/config.py` resolves a relative key path against the CURRENT DIRECTORY — which
        for a run is the throwaway worktree — and the estate document records the result. The
        worktree is deleted when the run ends, so a relative value leaves a range whose key
        cannot be found at teardown (2026-10-14, run-3aaf37f1, four attempts).
        """
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PATH": config.driver_path(),
               # The deploy banner prints every credential; this log is captured to disk and
               # served over HTTP, so ask the engine to redact the console (F-056/F-070).
               "TEZ_REDACT_CONSOLE": "1"}
        # A6: the engine's teardown_stage copies the run's test folder here BEFORE it
        # destroys the comp workspace — the workspace is destroy-bound, the run dir outlives
        # it, so evidence survives the range it came from (run-14ac7f14: 30MB of team logs
        # and red state were saved only by an operator's last-minute manual archive).
        if run_dir:
            env["TEZ_EVIDENCE_DIR"] = str(Path(run_dir) / "evidence")
        # Catalog tokens ride the child env: the engine reads them by token_env name, so
        # no secret is written into the worktree, the run record or the comp workspace.
        env.update(nodes.token_env(nodes.load()))
        # A gcp run's service-account key materializes as a per-run 0600 file inside the
        # run dir (it dies with the run's retention) and the engine reads its PATH via
        # TEZ_GCP_CREDENTIALS_PATH — no secret in the worktree or the run record either.
        if str((params or {}).get("platform") or nodes.PROXMOX) == nodes.GCP:
            entry = nodes.gcp_entry()
            if not entry or not entry.get("credentials"):
                raise RunRefused(
                    "no gcp target in the node catalog (needs project, zone and the "
                    "service-account key) — add one before submitting a gcp run")
            if not entry.get("zone"):
                raise RunRefused("the gcp catalog entry is missing its zone")
            if not run_dir:
                raise RunRefused("a gcp run needs its run dir to place the credentials")
            creds_path = Path(run_dir) / "gcp-sa.json"
            creds_path.write_text(entry["credentials"])
            os.chmod(creds_path, 0o600)
            env["TEZ_GCP_CREDENTIALS_PATH"] = str(creds_path)
            env["TEZ_GCP_ZONE"] = str(entry["zone"])
        key = config.engine_proxmox_file()
        if key and Path(key).is_file():
            key = Path(key).resolve()
            env["TEZ_SSH_PRIVATE_KEY_PATH"] = str(key)
            # bad-auto reads `<deploy.ssh_key>.pub` beside the private key, and a run host may
            # hold only the private half — the assume-breach red01 deploy then died on
            # FileNotFoundError AFTER the range itself was built (2026-10-14). The public half
            # is in the engine env; materialize it so the two halves always travel together.
            pub = key.with_name(key.name + ".pub")
            public = env.get("TEZ_SSH_PUBLIC_KEY")
            if not pub.exists() and public:
                pub.write_text(public.strip() + "\n")
        if params:
            if isinstance(params.get("portal_open"), bool):
                env["TEZ_PORTAL_OPEN"] = "1" if params["portal_open"] else "0"
            if params.get("thin_headroom") not in (None, ""):
                env["TEZ_THIN_HEADROOM"] = str(params["thin_headroom"])
        return env

    @staticmethod
    def _workspace(record, comp_src):
        """The workspace a run acts in.

        An explicit `comp_dir` wins for ANY action: a scrim of an already-deployed range must
        act on the workspace that holds it (`--skip-deploy`), not a fresh seed, and the range
        actions get theirs resolved by `_range_workspace` into `_destroy_comp_dir`.
        """
        explicit = (record["params"].get("comp_dir")
                    or record["params"].get("_destroy_comp_dir"))
        if explicit:
            return Path(explicit)
        ws = workspaces.seed_workspace(comp_src, Path(record["run_dir"]) / "comp")
        overrides = (record.get("params") or {}).get("compfile_overrides")
        if isinstance(overrides, dict) and overrides:
            workspaces.apply_compfile_overrides(ws, overrides)
        return ws

    def _run_nodes_file(self, params, run_dir):
        """The run's selected nodes, in the engine's nodes.json schema.

        Only the selection is written (a token_env name per node, never a token) — the
        values ride the child env from _driver_env()."""
        selected = [str(x) for x in (params.get("nodes") or [])]
        if not selected:
            return None
        path = run_dir / "nodes.json"
        path.write_text(json.dumps(nodes.run_list(nodes.load(), selected), indent=2))
        return path

    def _emit(self, run_id, kind, stage="", data=None):
        """Record an event AND push it to the bus — one path, so a subscriber sees exactly
        what the cursor replays.

        Recording without publishing is why `watch_run` subscribers and the SSE stream sat
        silent on a live run while the store filled up: `EventBus.publish` had no caller."""
        event = self.store.add_event(run_id, kind, stage=stage, data=data)
        self.bus.publish(run_id, event)
        return event

    # Minimum length for an estate-secret value to be worth scrubbing from a run log.
    # Lowered from 8 (audit finding 226): short generated passwords were invisible to the
    # scrub. Four is the considered floor — values are matched as WHOLE strings, so a
    # 1-3 char minimum would mangle unrelated text (replacing "abc" hits every "abc" in
    # the log), while 4+ char generated secrets are specific enough to match safely.
    _SECRET_MIN_LEN = 4

    @staticmethod
    def _secret_values(ws):
        """Every secret the estate document holds, long enough to be worth matching."""
        values = set()
        flat = estate.load_flat(ws)
        for key, value in flat.items():
            # Team passwords live under the single flat key `teams` (the roster/secrets
            # sections flatten into it), so a *password*-shaped key filter missed every one
            # of them (F-056).
            if key != "teams" and not any(word in key for word in
                                          ("password", "token", "secret", "cred")):
                continue
            if isinstance(value, str) and len(value) >= RunManager._SECRET_MIN_LEN:
                values.add(value)
            elif isinstance(value, dict):
                for item in value.values():
                    if isinstance(item, str) and len(item) >= RunManager._SECRET_MIN_LEN:
                        values.add(item)
                    elif isinstance(item, dict):
                        values.update(v for v in item.values()
                                      if isinstance(v, str) and len(v) >= RunManager._SECRET_MIN_LEN)
        return values

    def _scrub_run_log(self, run):
        """Replace any estate secret that reached `run.log` (the driver's banner printed them).

        Six successful deploys in the 2026-12 review wrote admin/scoring/team credentials to
        their own log, and one error tail quoted a box password. Fixing the banner is the
        engine's job (workstream D6); this is the last-resort scrub for logs already written,
        including a driver that prints them again. Secrets are matched as whole values so a
        short token cannot mangle unrelated text.
        """
        path = (run or {}).get("log_path")
        ws = Path(run["run_dir"]) / "comp" if run and run.get("run_dir") else None
        if not path or not ws or not ws.is_dir():
            return
        try:
            secrets = {v for v in self._secret_values(ws) if len(v) >= self._SECRET_MIN_LEN}
            if not secrets:
                return
            text = Path(path).read_text(errors="replace")
            scrubbed = text
            for value in sorted(secrets, key=len, reverse=True):
                scrubbed = scrubbed.replace(value, "<redacted>")
            if scrubbed != text:
                Path(path).write_text(scrubbed)
                log.warning("scrubbed %d secret value(s) from %s", len(secrets), path)
            # A log written before the 0600-on-creation fix stays 0644; scrub time is the
            # last moment this process touches it.
            os.chmod(path, 0o600)
        except Exception:  # a scrub must never fail the run that already finished
            log.exception("could not scrub the run log for %s", run.get("id"))

    @staticmethod
    def _append_run_log(run, message):
        """Append an operator-facing line to a run's own log.

        A run can fail before its driver is spawned (a failed fetch, a missing workspace):
        its log file then stayed at zero bytes and the board showed "failed" with no way to
        see why. The log is the first place an operator looks, so every terminal state lands
        there as well as in the store and the journal."""
        path = (run or {}).get("log_path")
        if not path:
            return
        try:
            with open(path, "a+", encoding="utf-8", errors="replace") as fh:
                fh.seek(0, 2)
                if fh.tell():
                    fh.write("\n")
                fh.write(f"[dashboard] {message}\n")
            # Covers a log created before the 0600-on-creation fix.
            os.chmod(path, 0o600)
        except OSError as exc:
            log.warning("cannot append to run log %s: %s", path, exc)

    def _run(self, record, comp_src, engine_ref):
        run_id = (record or {}).get("id") or "<unknown>"
        run_dir = Path(record["run_dir"]) if (record or {}).get("run_dir") else None
        proc = None
        log_fh = None
        try:
            # A cancel can land while the worker is still provisioning (before Popen): do not
            # spend a worktree on a run the operator already asked to stop.
            if self._cancel_requested(run_id):
                self._finish(run_id, None, cancelling=True)
                return
            ws = self._workspace(record, comp_src)
            worktree = run_dir / "engine"
            engine_used = self._provision_worktree(worktree, engine_ref, run_dir)
            # What actually runs, in the record: `engine_ref` is what was ASKED for (a branch
            # name), `engine_head` the commit that ref resolved to at the cut.
            self.store.update_run(run_id, engine_head=engine_used["commit"])
            nodes_file = self._run_nodes_file(record["params"], run_dir)
            cmd = build_command(record["action"], record["comp_id"], ws, record["params"],
                                nodes_file)
            child_env = self._driver_env(record["params"], run_dir)
            # The run's own control file (deploy_lib/pause.py reads it): a per-run path, so a
            # request cannot outlive its run into a shared workspace.
            child_env["TEZ_PAUSE_FILE"] = str(run_dir / "pause")
            # The portal ops channel (portal_ops → portal .env): the URL the deployed portal
            # pushes reset requests to, and this range's own token.
            if config.public_url():
                child_env["TEZ_OPS_URL"] = config.public_url()
                token = self.store.token_for_range(str(ws.resolve()))
                if token:
                    child_env["TEZ_OPS_TOKEN"] = token
            # `log` is the module logger; the file handle gets its own name so a run's
            # output stream can never shadow the service log.
            log_fh = open(record["log_path"], "w")
            os.chmod(record["log_path"], 0o600)
            log_fh.write(f"$ engine {engine_used['ref']} @ {engine_used['commit'][:12]}\n")
            # F-208: the command can carry caller-supplied credentials (`extra_args` is
            # appended verbatim by build_command). Redact the echoed/logged copy only —
            # the driver still receives the real cmd via Popen below.
            log_fh.write("$ " + " ".join(_redact_cmd(cmd)) + "\n")
            log_fh.flush()
            # Keep a request made while the run was still provisioning: writing "running" over
            # it would make the operator's click look lost.
            state = "pausing" if (run_dir / "pause").exists() else "running"
            self.store.update_run(run_id, state=state, started_at=time.time())
            # The cut is announced here: carry the resolved commit so a subscriber need not
            # trust `engine_ref` alone for what this run executes. F-208: `cmd` is redacted
            # before it reaches the event store, the SSE stream and the MCP cursor — a
            # credential in extra_args must not be echoed to every subscriber.
            self._emit(run_id, "lifecycle", data={"state": state, "cmd": _redact_cmd(cmd),
                                                  "engine_ref": engine_ref,
                                                  "engine_head": engine_used["commit"]})
            log.info("started %s %s/%s at %s", run_id, record["comp_id"],
                     record["action"], engine_used["commit"][:12])
            proc = subprocess.Popen(cmd, cwd=str(worktree), stdout=log_fh,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                    start_new_session=True, env=child_env)
            with self._lock:
                self._procs[run_id] = proc
            # The process GROUP id, which `start_new_session=True` makes equal to the pid: a
            # restart kills this to stop the whole driver tree before reclaiming under it
            # (F-094). A pid alone would leave its children driving the range.
            self.store.update_run(run_id, pid=proc.pid, pgid=proc.pid)
            # The cancel may have landed between the pre-flight check and Popen; signal the
            # process now instead of letting a full deploy run under a teardown.
            if self._cancel_requested(run_id):
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            self._track_stages(run_id, ws, proc, record["action"])
            rc = proc.wait()
            self._finish(run_id, rc, cancelling=rc < 0)
        except Exception as exc:  # a crashed run must end as a failed run, not a ghost
            # The traceback goes to the journal (where the exception would otherwise vanish
            # because this worker is not in uvicorn's request path) and the summary to the
            # run's own log (where the operator looks).
            log.exception("run %s (%s/%s) crashed", run_id, (record or {}).get("comp_id"),
                          (record or {}).get("action"))
            if proc is not None and proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                except OSError as kill_exc:
                    log.warning("cannot stop run %s process group: %s", run_id, kill_exc)
            self._finish(run_id, None, error=f"{type(exc).__name__}: {exc}")
        finally:
            if log_fh is not None:
                try:
                    log_fh.close()
                except OSError:
                    pass
            if run_dir is not None:
                # Never discard the range's workspace while its range exists: the estate
                # document (run id, ownership, teardown journal) is the sanctioned way to
                # finish a failed teardown (known-issues: a deleted per-run workspace strands
                # its range).
                try:
                    workspaces.release(run_dir, self._range_retired(record))
                except Exception:
                    log.exception("cannot release the worktree of run %s", run_id)
                (run_dir / "bad-auto").unlink(missing_ok=True)
                (run_dir / "pause").unlink(missing_ok=True)
            subprocess.run(["git", "-C", str(self.engine_repo), "worktree", "prune"],
                           capture_output=True)

    def _range_retired(self, record):
        """Whether the range this run acted on is retired, so its workspace may be released."""
        key = ranges.range_key(record)
        rng = next((r for r in ranges.build_ranges(self.store) if r["key"] == key), None)
        return bool(rng and rng["state"] == "retired")

    def _derived_error(self, run_id):
        """One redacted cause line for a failed run that never raised (or a note when none)."""
        from dashboard import diagnose
        run = self.store.get_run(run_id)
        if not run:
            return None
        try:
            text, base, _size, first_line = diagnose._log_tail(run)
            cause = diagnose.find_cause(text, base, first_line) if text else None
        except Exception:  # never turn bookkeeping into the failure
            log.exception("could not derive a cause for %s", run_id)
            return None
        if cause and cause.get("quote"):
            return cause["quote"][:400]
        return f"exit rc={run.get('returncode')} with no diagnostic line (see run.log)"

    def _record_verdict(self, run, ended_at):
        """Copy the scrim's own verdict onto the run record (and nothing else).

        The harness's `test.json` is the only place a rehearsal's outcome exists; without
        this the board reports a 0-interaction run as `succeeded rc=0`. Attribution is by
        time-in-workspace (dashboard/evidence.py), so a run never inherits a set another run
        produced — the three mislabelled run records the 2026-12 archive review found.
        """
        if not run or not run.get("run_dir"):
            return
        found = evidence.latest_verdict(run["run_dir"], run.get("started_at"), ended_at,
                                        run_id=run["id"])
        if not found:
            return
        gates = json.dumps(found["gates"], sort_keys=True) if found.get("gates") else None
        try:
            self.store.update_run(run["id"], verdict=found["verdict"], score=found["score"],
                                  gates=gates, evidence_key=found["key"],
                                  engine_run_id=found.get("engine_run_id"))
        except Exception:  # a verdict must never turn a finished run into a crash
            log.exception("could not record the verdict for %s", run["id"])
            return
        self._append_run_log(
            run, f"verdict: {found['verdict']} (score {found['score']}, set {found['key']})")
        self._emit(run["id"], "lifecycle",
                   data={"verdict": found["verdict"], "score": found["score"],
                         "evidence_key": found["key"]})

    def _finish(self, run_id, rc, error=None, cancelling=False):
        if error is not None:
            state = "failed"
        elif rc == 0:
            state = "succeeded"
        elif cancelling or self._cancel_requested(run_id):
            state = "cancelled"
        else:
            state = "failed"
        ended = time.time()
        if error is None and state == "failed":
            # A driver that exits non-zero without raising leaves `error` NULL (104 of 105
            # failed rows in the 2026-12 review). The cause is in the log the run already
            # wrote; diagnose's extractor is the one place that knows how to find and
            # redact it, so ask it instead of storing a bare rc.
            error = self._derived_error(run_id)
        self.store.update_run(run_id, state=state, returncode=rc, error=error, ended_at=ended)
        run = self.store.get_run(run_id) or {}
        self._record_verdict(run, ended)
        detail = f"{state}"
        if rc is not None:
            detail += f" rc={rc}"
        if error:
            detail += f": {error}"
        self._append_run_log(run, detail)
        self._scrub_run_log(run)
        self._emit(run_id, "lifecycle",
                   data={"state": state, "returncode": rc, "error": error})
        if state in ("failed", "cancelled"):
            log.warning("run %s %s/%s %s", run_id, run.get("comp_id"), run.get("action"), detail)
        else:
            log.info("run %s %s/%s %s", run_id, run.get("comp_id"), run.get("action"), detail)
        # A clean teardown retires the range: close its portal channel (a destroyed range's
        # portal kept pushing reset requests) and resolve the requests it can never action.
        if state == "succeeded" and run.get("action") == "destroy":
            key = ranges.range_key(run)
            self.store.unpublish_student_range(key)
            self.store.revoke_range_token(key)
            self.store.close_requests_for_range(key)
        # A deploy that failed holding recorded VMs poisons its own retry: the next
        # preflight collides on exactly those vmids/bridges (2026-11-06: run-90f48b3a
        # failed at phase 3 and every later deploy refused on vmid 1420 / bridge vmbr121
        # until a destroy ran). The reclaim is AUTOMATIC (boss directive 2026-11-08): the
        # moment a failed deploy comes to rest, the dashboard submits its destroy. The
        # opt-in checkbox version sat unticked under time pressure and the poisoned-retry
        # trap stayed armed. A cancel is still the operator's own hand on the wheel — it
        # rests as `cancelled`, not `failed`, and never reclaims — and a deploy that
        # crashed before recording any VM reclaims nothing (no-op by design below).
        if state in ("failed", "cancelled") and self._owns_workspace(run, state):
            # The intent is persisted BEFORE the reclaim is submitted: a crash in that window
            # leaves `reclaim_state=pending`, and the next start resumes it (F-096).
            self.store.update_run(run_id, reclaim_state="pending")
            self._auto_reclaim(run, rc, state=state)
        # An approved reset request rides the redeploy run that resolves it: a clean exit
        # is `done`, anything else is `failed` (the team's chip frees the box either way —
        # done/denied/failed all allow a new request). The update is conditional so the
        # approval route (which links approved_run after submit returns) can never overwrite
        # a resolution that already happened.
        for req in self.store.requests_for_run(run_id):
            outcome = "done" if state == "succeeded" else "failed"
            if self.store.resolve_request_if_approved(req["id"], outcome):
                self._emit(run_id, "request", data={"request": req["id"],
                                                    "status": outcome, "team": req["team"],
                                                    "box": req["box"]})

    def _owns_workspace(self, run, state):
        """Whether this run built the range in its own workspace, so reclaiming it is safe.

        Only a run that created the range may reclaim it: a deploy always does; a scrim does
        only when it ran its own deploy (a `--skip-deploy` scrim borrowed someone else's
        range, and destroying it would be the cross-range teardown the tag guard exists to
        stop). A cancel reclaims too (run-1062d3da left 9 VMIDs and 2 bridges that blocked
        the next deploy for two hours) unless the caller asked to keep the range.
        """
        if not run.get("run_dir"):
            return False
        params = run.get("params") or {}
        if params.get("keep_range"):
            log.info("run %s asked to keep its range — not reclaiming", run["id"])
            return False
        action = run.get("action")
        if action == "deploy":
            return True
        if action == "scrim":
            return not params.get("skip_deploy")
        return False

    def _auto_reclaim(self, run, rc, state="failed"):
        """Submit the destroy that reclaims a failed or cancelled deploy's leftovers.

        Reuses the one reclaim path that is proven against these workspaces — a destroy run
        walking the estate document — rather than reaching for Proxmox from the dashboard.
        Reclaim failures are logged onto the failed run itself: the deploy already failed,
        and a second traceback from the cleanup must not bury the first cause.

        The row's `reclaim_state` is the journal: `pending` is written by the caller before
        this acts, and this transitions it to `submitted` (with the reclaim run linked) or
        `skipped`. A resumed `pending` therefore submits exactly the reclaim the crash lost,
        and a row already `submitted` never announces its reclaim event twice (F-096).
        """
        run_id = run["id"]
        if run.get("reclaim_state") in ("submitted", "manual"):
            return
        ws = Path(run["run_dir"]) / "comp" if run.get("run_dir") else None
        if not ws or not ws.is_dir():
            log.info("auto-reclaim for %s: no workspace to walk, nothing to reclaim", run_id)
            self.store.update_run(run_id, reclaim_state="skipped")
            self._append_run_log(run, "reclaim skipped: workspace missing")
            return
        if not ranges.has_vms(ws):
            # Nothing recorded does NOT mean nothing to do: the engine refused this workspace
            # before it wrote its estate document, its slot reservations then blocked every
            # later deploy of the competition for the whole TTL, and the range could never
            # leave the board. The destroy is a clean no-op there and releases the slots.
            log.info("auto-reclaim for %s: workspace records no VMs — submitting the "
                     "no-op reclaim that releases its slots", run_id)
            self._append_run_log(run, "reclaim: workspace records no VMs — releasing its slots")
        try:
            # templates are what a practice range exists to validate and what makes the retry
            # affordable: a failed deploy reclaims its VMs, never the goldens phase 4 built
            created = self.submit(run["comp_id"], "destroy", run.get("engine_ref"),
                                  {"comp_dir": str(ws), "teams_only": True,
                                   "reason": f"auto-reclaim after {run_id} {state} (rc={rc})"})
        except Exception as exc:  # the deploy already failed: a refused reclaim is a note,
            log.warning("auto-reclaim for %s refused: %s", run_id, exc)
            self.store.update_run(run_id, reclaim_state="skipped")
            self._append_run_log(run, f"auto-reclaim refused: {exc}")
            return
        self.store.update_run(run_id, reclaim_state="submitted", reclaim_run=created["id"])
        log.warning("auto-reclaim destroy %s submitted for %s %s (%s)",
                    created["id"], run.get("action"), run_id, state)
        self._append_run_log(run, f"auto-reclaim destroy submitted: {created['id']}")
        self._emit(run_id, "lifecycle", data={"state": "failed", "auto_reclaim_run": created["id"]})

    def _requeue_teardown(self, run):
        """Re-submit an orphaned destroy: teardown is idempotent and journal-resumable.

        A destroy killed mid-plan leaves whole tiers standing and its journal marking the steps
        that did finish, so the same run shape finishes the job. Nothing else retries it: the
        row is terminal, and a range whose teardown merely failed stays resolvable but needs
        someone to press the button.
        """
        params = run.get("params") or {}
        ws = params.get("_destroy_comp_dir") or params.get("comp_dir")
        if not ws or not Path(ws).is_dir():
            log.info("not re-queueing teardown %s: its workspace is gone", run["id"])
            return
        onward = {key: params[key] for key in ("teams_only", "keep_templates", "keep_red",
                                               "end_of_competition", "platform")
                  if params.get(key) is not None}
        onward["comp_dir"] = str(ws)
        onward["reason"] = f"re-queued after {run['id']} was orphaned mid-teardown"
        try:
            created = self.submit(run["comp_id"], "destroy", run.get("engine_ref"), onward)
        except Exception as exc:                       # the original failure stays the headline
            log.warning("re-queue of teardown %s refused: %s", run["id"], exc)
            return
        log.warning("re-queued teardown %s as %s (%s)", run["id"], created["id"], run["comp_id"])

    def _cancel_requested(self, run_id):
        _, events = self.store.get_events(run_id, 0)
        return any(e.get("state") == "cancelling" for e in events if e["kind"] == "lifecycle")

    # ---- worktree provisioning ----

    def _resolve_ref(self, engine_ref):
        """The ref a run's worktree is actually cut at.

        A branch name used to mean the engine clone's LOCAL branch, which nothing in this
        service ever updates (ensure_repos only clones when missing, and only the competitions
        clone gets pulled) — so every run executed whatever that branch was at clone time.
        Measured 2026-10-14: the clone sat 9 commits behind origin/main and three runs ran the
        stale engine while reporting `engine_ref: main`. Prefer the freshly fetched
        remote-tracking branch; SHAs and tags pass through unchanged (an unknown name still
        fails at `worktree add` with git's own message).
        """
        if not engine_ref:
            return engine_ref
        probe = subprocess.run(
            ["git", "-C", str(self.engine_repo), "rev-parse", "--verify", "--quiet",
             f"refs/remotes/origin/{engine_ref}"], capture_output=True)
        return f"origin/{engine_ref}" if probe.returncode == 0 else engine_ref

    def _provision_worktree(self, worktree, engine_ref, run_dir):
        # A discarded fetch return code is how a whole round executed `2358606` while its
        # records said `main`: `_resolve_ref` then resolved origin/main from whatever cached
        # remote-tracking ref was on disk, and the run executed an older revision than the one
        # the UI reported. A run that cannot guarantee which code it will execute must not
        # start, so a failed fetch refuses (naming the ref and git's error) before any worktree.
        fetch = _fetch_origin(self.engine_repo)
        if fetch.returncode != 0:
            raise RunRefused(f"cannot fetch engine ref {engine_ref!r} from origin: "
                             f"{fetch.stderr.strip()[-200:]}")
        resolved = self._resolve_ref(engine_ref)
        proc = subprocess.run(["git", "-C", str(self.engine_repo), "worktree", "add",
                               "--detach", str(worktree), resolved],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            raise RunRefused(f"cannot cut engine worktree at {engine_ref!r}: "
                             f"{proc.stderr.strip()[-200:]}")
        head = subprocess.run(["git", "-C", str(worktree), "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        # Per-run configuration. A worktree is a fresh checkout and both config surfaces are
        # gitignored, so the run carries its own: `.env` (canonical TEZ_* names, which
        # estate/config.py resolves through its _SPEC) and, when the operator has one, the
        # native `tezcatlipoca.toml` profile. Without at least one of them a driver starts
        # with no endpoint, node or API token.
        env_file = config.engine_env_file()
        if env_file:
            shutil.copy2(env_file, worktree / ".env")
        profile = config.engine_config_file()
        if profile:
            shutil.copy2(profile, worktree / "tezcatlipoca.toml")
        proxmox = config.engine_proxmox_file()
        if proxmox:
            shutil.copy2(proxmox, worktree / "proxmox")
            os.chmod(worktree / "proxmox", 0o600)
        badauto = config.badauto_path()
        if badauto:
            (run_dir / "bad-auto").symlink_to(badauto)
        vendor = worktree / "vendor"
        vendor.mkdir(exist_ok=True)
        nakon = config.nakon_path()
        if nakon:
            slot = vendor / "nakon"
            if slot.is_symlink() or slot.is_file():
                slot.unlink()
            elif slot.exists():
                shutil.rmtree(slot, ignore_errors=True)  # empty submodule slot from the worktree
            slot.symlink_to(nakon)
        else:
            subprocess.run(["git", "-C", str(worktree), "submodule", "update", "--init",
                            "vendor/nakon"], capture_output=True)
        return {"ref": resolved, "commit": head}

    # ---- stage tracking ----

    def _track_stages(self, run_id, ws, proc, action):
        if action in SINGLE_STEP_STAGES:
            # No engine phase signal for these: one stage at start, then just wait. Polling
            # the workspace's state here replayed the range's stale deploy phases under the
            # teardown's own run id.
            self._stage(run_id, SINGLE_STEP_STAGES[action], 1, 1)
            proc.wait()
            return
        last_phase, seen, since, held = 0, set(), time.time(), None
        emitted = set()
        while proc.poll() is None:
            if action in ("deploy", "plan") or action in RESUME_ACTIONS:
                last_phase = self._emit_deploy_phases(run_id, ws, last_phase, emitted)
                started = self._phase_from_log(self.runs_dir / run_id / "run.log")
                if started:
                    self._emit_phase(run_id, started, emitted)
                held = self._reflect_pause(run_id, ws, held)
            else:  # scrim: the harness's phases only, and only this run's manifests
                for phase in self._scrim_phases(ws, since):
                    if phase not in seen:
                        seen.add(phase)
                        self._stage(run_id, str(phase))
            time.sleep(2)
        if action in ("deploy", "plan") or action in RESUME_ACTIONS:
            self._emit_deploy_phases(run_id, ws, last_phase, emitted)

    def _emit_deploy_phases(self, run_id, ws, last_phase, emitted=None):
        phase = self._deploy_phase(ws)
        for n in range(last_phase + 1, phase + 1):
            self._emit_phase(run_id, n, emitted)
        return max(last_phase, phase)

    def _emit_phase(self, run_id, n, emitted=None):
        """One stage per phase: the driver's start banner and the document's completion both
        fire, whichever lands first is the truthful label."""
        if emitted is not None:
            if n in emitted:
                return
            emitted.add(n)
        self._stage(run_id, f"phase {n}/8 {PHASE_NAMES.get(n, '')}".strip(), n, 8)

    @staticmethod
    def _phase_from_log(path):
        """The phase the driver last announced ("[7/8] ...") — last_phase only moves on
        completion, so a long phase used to read as the one before it."""
        try:
            text = Path(path).read_text(errors="replace")
        except OSError:
            return 0
        found = re.findall(r"^\[(\d)/8\]", text, re.M)
        return int(found[-1]) if found else 0

    def _reflect_pause(self, run_id, ws, held):
        """Mirror the driver's boundary hold into the run's state and event stream.

        The driver writes the held phase to the estate document and never to stdout, so this
        poll is the observer's only signal — and the marker clearing again is the resume."""
        now = self._deploy_held(ws)
        if now == held:
            return held
        if now is None:
            self.store.update_run(run_id, state="running")
            self._emit(run_id, "lifecycle", data={"state": "running", "resumed": True})
        else:
            self.store.update_run(run_id, state="paused", stage=f"paused after phase {now}/8")
            self._emit(run_id, "lifecycle", stage=f"paused after phase {now}/8",
                       data={"state": "paused", "after_phase": now})
        return now

    @staticmethod
    def _deploy_held(ws):
        # estate.state.load_flat's flat view (the document's run section).
        try:
            return estate.load_flat(ws).get("paused_after_phase")
        except Exception:      # a tracker poll must never kill the run it observes
            return None

    def _stage(self, run_id, stage, index=None, total=None):
        self.store.update_run(run_id, stage=stage)
        self._emit(run_id, "stage", stage=stage,
                   data={"stage": stage, "index": index, "total": total})

    @staticmethod
    def _deploy_phase(ws):
        # The estate document's run.last_phase.
        try:
            return int(estate.load_flat(ws).get("last_phase") or 0)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _scrim_phases(ws, since):
        """The harness's phases in the order each manifest lists them, from the manifests
        written since `since`.

        The workspace is shared across runs, so a `--skip-deploy` scrim that read every
        manifest replayed a previous run's phases (and a set delivered them unordered)."""
        found = []
        for manifest in sorted(Path(ws).glob(".automated-tests/*/run.json")):
            try:
                if manifest.stat().st_mtime < since:
                    continue
                entries = json.loads(manifest.read_text()).get("phases") or []
            except (OSError, ValueError):
                continue
            for entry in entries:
                phase = entry.get("phase")
                if phase is not None and phase not in found:
                    found.append(phase)
        return found

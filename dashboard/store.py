"""SQLite run store: run records + the append-only event log per run.

Durable across service restarts: a run's state/outcome and its stage events survive,
so a reconnecting client recovers via the event cursor instead of polling."""

import json
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, comp_id TEXT NOT NULL, action TEXT NOT NULL,
    engine_ref TEXT, engine_head TEXT, params TEXT NOT NULL DEFAULT '{}',
    state TEXT NOT NULL, stage TEXT NOT NULL DEFAULT '',
    run_dir TEXT, log_path TEXT, pid INTEGER,
    returncode INTEGER, error TEXT,
    -- The scrim's own verdict, recorded when the run finishes. Without these the board
    -- calls a 0-interaction rehearsal `succeeded rc=0` (the estate's most repeated finding):
    -- the verdict existed only inside comp/.automated-tests/<key>/test.json.
    verdict TEXT, score INTEGER, gates TEXT, evidence_key TEXT, engine_run_id TEXT,
    -- The driver's process group (it is spawned start_new_session, so pgid == its pid):
    -- a restart must SIGKILL the whole tree before reclaiming the workspace under it.
    pgid INTEGER, terminated_pid INTEGER,
    -- Reconciliation journal: "pending" is written BEFORE a reclaim is submitted (so a crash
    -- in that window is resumed by the next start), then "submitted"/"skipped"/"manual".
    reclaim_state TEXT, reclaim_run TEXT,
    created_at REAL NOT NULL, started_at REAL, ended_at REAL
);
CREATE TABLE IF NOT EXISTS events (
    run_id TEXT NOT NULL, seq INTEGER NOT NULL, ts REAL NOT NULL,
    kind TEXT NOT NULL, stage TEXT NOT NULL DEFAULT '', data TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    range_key TEXT NOT NULL, comp_id TEXT NOT NULL, portal_id TEXT NOT NULL,
    team TEXT NOT NULL, box TEXT NOT NULL,
    requested_at TEXT, requested_by TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    approved_run TEXT,
    created_ts REAL NOT NULL,
    UNIQUE (range_key, portal_id)
);
CREATE TABLE IF NOT EXISTS student_publications (
    comp_id TEXT PRIMARY KEY, range_key TEXT NOT NULL UNIQUE,
    run_id TEXT NOT NULL, id TEXT NOT NULL UNIQUE, title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS range_tokens (
    token TEXT PRIMARY KEY, range_key TEXT NOT NULL, comp_id TEXT NOT NULL,
    created_ts REAL NOT NULL
);
-- A range reclaimed outside the run queue (`destroy-competition.py --orphan-*`): the
-- workspace was deleted and the VMs destroyed by tag, so no `destroy` run ever reaches the
-- runs table. Without this ledger the stale document still reads live.
CREATE TABLE IF NOT EXISTS range_retires (
    range_key TEXT PRIMARY KEY, comp_id TEXT NOT NULL, by TEXT NOT NULL,
    created_ts REAL NOT NULL
);
"""


class RunIdCollision(Exception):
    """The run id already exists in the runs table (a UUID prefix collision, F-224).

    Raised by `create_run` so the caller (runner.submit) can regenerate the id and retry,
    instead of the IntegrityError surfacing as an unhandled 500.
    """


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        # The store holds every range token and every run's provenance: never group/world
        # readable. Create default is umask-based (0644 under 022).
        os.chmod(path, 0o600)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(_SCHEMA)
            # A data dir created before `engine_head` exists: CREATE TABLE IF NOT EXISTS leaves
            # the old table untouched, and every run record must be able to state what ran.
            columns = {r[1] for r in self._db.execute("PRAGMA table_info(runs)")}
            for column, kind in (("verdict", "TEXT"), ("score", "INTEGER"),
                                 ("gates", "TEXT"), ("evidence_key", "TEXT"),
                                 ("engine_run_id", "TEXT"), ("pgid", "INTEGER"),
                                 ("terminated_pid", "INTEGER"), ("reclaim_state", "TEXT"),
                                 ("reclaim_run", "TEXT")):
                if column not in columns:
                    # Additive only: an old data dir keeps every row, and a run recorded
                    # before this migration simply has a null verdict.
                    self._db.execute(f"ALTER TABLE runs ADD COLUMN {column} {kind}")
            if "engine_head" not in columns:
                self._db.execute("ALTER TABLE runs ADD COLUMN engine_head TEXT")
            self._db.commit()

    def create_run(self, run_id, comp_id, action, engine_ref, params, run_dir, log_path):
        created = time.time()
        # Keep an absent log path NULL: `str(None)` used to record the literal "None", and a
        # later append (or log open) then created a file named `None` in the service's cwd.
        logged = str(log_path) if log_path is not None else None
        with self._lock:
            try:
                self._db.execute(
                    "INSERT INTO runs (id, comp_id, action, engine_ref, params, state, run_dir, "
                    "log_path, created_at) VALUES (?,?,?,?,?, 'queued', ?,?,?)",
                    (run_id, comp_id, action, engine_ref, json.dumps(params), str(run_dir),
                     logged, created))
                self._db.commit()
            except sqlite3.IntegrityError as exc:
                self._db.rollback()
                # F-224: a primary-key collision on the run id. The caller regenerates the
                # id and retries; surfacing the raw IntegrityError was an unhandled 500.
                raise RunIdCollision(f"run id {run_id!r} already exists") from exc
        # The inserted record, not a re-read: a transient read failure here handed the
        # caller None, which then died unpacking in the worker and left the queued row
        # behind forever with no process (2026-10-15 run-31072cb0).
        return {"id": run_id, "comp_id": comp_id, "action": action, "engine_ref": engine_ref,
                "params": params, "state": "queued", "stage": "", "run_dir": str(run_dir),
                "log_path": logged, "pid": None, "returncode": None, "error": None,
                "engine_head": None, "created_at": created, "started_at": None, "ended_at": None}

    def update_run(self, run_id, **fields):
        allowed = {"state", "stage", "pid", "returncode", "error", "started_at", "ended_at",
                   "engine_head", "verdict", "score", "gates", "evidence_key", "engine_run_id",
                   "pgid", "terminated_pid", "reclaim_state", "reclaim_run"}
        sets = ", ".join(f"{k} = ?" for k in fields if k in allowed)
        vals = [v for k, v in fields.items() if k in allowed]
        with self._lock:
            self._db.execute(f"UPDATE runs SET {sets} WHERE id = ?", (*vals, run_id))
            self._db.commit()

    def update_run_if_state(self, run_id, expected, **fields):
        """A state transition that is only valid from `expected` states.

        Check-then-write let a pause request resurrect a deploy that finished between the read
        and the update (state pausing with no worker) — the range then boarded as building
        forever. Returns whether the row moved; False means the run left the expected states
        and the caller must not announce a transition.
        """
        allowed = {"state", "stage", "pid", "returncode", "error", "started_at", "ended_at",
                   "engine_head", "verdict", "score", "gates", "evidence_key", "engine_run_id",
                   "pgid", "terminated_pid", "reclaim_state", "reclaim_run"}
        sets = ", ".join(f"{k} = ?" for k in fields if k in allowed)
        vals = [v for k, v in fields.items() if k in allowed]
        expected = tuple(expected)
        marks = ", ".join("?" for _ in expected)
        with self._lock:
            cursor = self._db.execute(
                f"UPDATE runs SET {sets} WHERE id = ? AND state IN ({marks})",
                (*vals, run_id, *expected))
            self._db.commit()
            return cursor.rowcount > 0

    def get_run(self, run_id):
        # Reads take the same lock as writes: the connection is shared across the FastAPI
        # threadpool, and sqlite3 connections are not thread-safe even with
        # check_same_thread=False — concurrent drawer fetches could reset each other's
        # statements and made get_run transiently return nothing ("no such run" on a run
        # that plainly exists).
        with self._lock:
            row = self._db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._view(row) if row else None

    def list_runs(self, state=None, comp_id=None):
        sql, vals = "SELECT * FROM runs WHERE 1=1", []
        if state:
            sql += " AND state = ?"
            vals.append(state)
        if comp_id:
            sql += " AND comp_id = ?"
            vals.append(comp_id)
        sql += " ORDER BY created_at DESC"
        with self._lock:
            rows = self._db.execute(sql, vals).fetchall()
        return [self._view(r) for r in rows]

    def add_event(self, run_id, kind, stage="", data=None):
        """Append one event and return it in the SAME shape `get_events` yields.

        The returned dict is what the bus pushes (runner._emit), so a pushed event and a
        cursor replay can never drift into two shapes."""
        ts = time.time()
        with self._lock:
            seq = self._db.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM events WHERE run_id = ?",
                (run_id,)).fetchone()[0]
            self._db.execute(
                "INSERT INTO events (run_id, seq, ts, kind, stage, data) VALUES (?,?,?,?,?,?)",
                (run_id, seq, ts, kind, stage, json.dumps(data or {})))
            self._db.commit()
        return {"seq": seq, "ts": ts, "kind": kind, "stage": stage, **(data or {})}

    def get_events(self, run_id, since=0):
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM events WHERE run_id = ? AND seq > ? ORDER BY seq",
                (run_id, since)).fetchall()
        events = [{"seq": r["seq"], "ts": r["ts"], "kind": r["kind"], "stage": r["stage"],
                   **json.loads(r["data"])} for r in rows]
        nxt = events[-1]["seq"] if events else since
        return nxt, events

    @staticmethod
    def _view(row):
        v = dict(row)
        v["params"] = json.loads(v["params"])
        return v

    # ---- reset requests (the portal's push; the dashboard is the status authority) ----

    def upsert_requests(self, range_key, comp_id, rows):
        """Insert unknown requests, then answer with THIS store's status per portal id.

        The portal pushes its whole list every sync; the response's statuses are
        authoritative and it converges toward them, so an approve/deny/reset-run outcome
        reaches the team without any dashboard → portal path. New rows always start
        `pending` regardless of what the portal claims (only the dashboard resolves)."""
        statuses = {}
        with self._lock:
            for row in rows:
                portal_id = str(row.get("id") or "")
                if not portal_id:
                    continue
                cur = self._db.execute(
                    "SELECT id, status FROM requests WHERE range_key = ? AND portal_id = ?",
                    (range_key, portal_id)).fetchone()
                if cur:
                    statuses[portal_id] = cur["status"]
                    continue
                self._db.execute(
                    "INSERT INTO requests (range_key, comp_id, portal_id, team, box, "
                    "requested_at, requested_by, status, created_ts) "
                    "VALUES (?,?,?,?,?,?,?,'pending',?)",
                    (range_key, comp_id, portal_id, str(row.get("team") or ""),
                     str(row.get("box") or ""), str(row.get("at") or ""),
                     str(row.get("by") or ""), time.time()))
                statuses[portal_id] = "pending"
            self._db.commit()
        return statuses

    def list_requests(self):
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM requests ORDER BY created_ts DESC").fetchall()
        return [dict(r) for r in rows]

    def claim_request(self, req_id):
        """Atomically take a reset request out of the approval queue.

        The route read the status, submitted a run, then wrote `approved`: two clicks (or two
        browser tabs) both passed the read and two redeploys ran for one request, leaving the
        first `approved_run` orphaned. The conditional UPDATE makes exactly one caller win;
        only pending/failed requests are claimable (a denied/done one cannot be re-approved).
        """
        with self._lock:
            cursor = self._db.execute(
                "UPDATE requests SET status = 'approved', approved_run = NULL "
                "WHERE id = ? AND status IN ('pending', 'failed')", (req_id,))
            self._db.commit()
            return cursor.rowcount > 0

    def deny_request(self, req_id):
        """Deny only a request that is still waiting; an approved one is already executing."""
        with self._lock:
            cursor = self._db.execute(
                "UPDATE requests SET status = 'denied' "
                "WHERE id = ? AND status IN ('pending', 'failed')", (req_id,))
            self._db.commit()
            return cursor.rowcount > 0

    def resolve_request_if_approved(self, req_id, status):
        """Resolve an approved request once, from whichever writer gets there first.

        The approval route links approved_run after submit returns, and the run's _finish
        resolves the request; an already-resolved request must not be overwritten (a late
        route write used to turn `done` back into `approved`).
        """
        with self._lock:
            cursor = self._db.execute(
                "UPDATE requests SET status = ? WHERE id = ? AND status = 'approved'",
                (status, req_id))
            self._db.commit()
            return cursor.rowcount > 0

    def set_request_status(self, req_id, status, approved_run=None):
        with self._lock:
            self._db.execute(
                "UPDATE requests SET status = ?, approved_run = ? WHERE id = ?",
                (status, approved_run, req_id))
            self._db.commit()
        return self.get_request(req_id)

    def get_request(self, req_id):
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM requests WHERE id = ?", (req_id,)).fetchone()
        return dict(row) if row else None

    def requests_for_run(self, run_id):
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM requests WHERE approved_run = ?", (run_id,)).fetchall()
        return [dict(r) for r in rows]

    def student_publications(self):
        with self._lock:
            rows = self._db.execute("SELECT * FROM student_publications ORDER BY title").fetchall()
        return [dict(row) for row in rows]

    def publish_student_range(self, comp_id, range_key, run_id, publication, title):
        range_key = str(Path(range_key).resolve())
        with self._lock, self._db:
            self._db.execute("INSERT OR IGNORE INTO student_publications VALUES (?, ?, ?, ?, ?)",
                             (comp_id, range_key, run_id, publication, title))
            row = self._db.execute(
                "SELECT * FROM student_publications WHERE comp_id = ?", (comp_id,)).fetchone()
        return dict(row) if row and (row["range_key"], row["run_id"]) == (range_key, run_id) else None

    def unpublish_student_range(self, range_key):
        with self._lock, self._db:
            self._db.execute("DELETE FROM student_publications WHERE range_key = ?",
                             (str(Path(range_key).resolve()),))

    # ---- per-range ops tokens (what a deployed portal presents at /api/ops/*) ----

    def mint_range_token(self, range_key, comp_id):
        token = secrets.token_urlsafe(24)
        # The retire/revoke paths resolve the workspace; key the row the same way or a symlinked
        # run dir leaves the old portal token behind after its range is gone.
        range_key = str(Path(range_key).resolve())
        with self._lock:
            # One token per WORKSPACE: the primary key is the token, so INSERT OR REPLACE
            # only replaced a row when the token collided, and a re-deploy into the same
            # workspace accumulated rows that token_for_range then picked arbitrarily.
            self._db.execute("DELETE FROM range_tokens WHERE range_key = ?", (range_key,))
            self._db.execute(
                "INSERT OR REPLACE INTO range_tokens (token, range_key, comp_id, created_ts) "
                "VALUES (?,?,?,?)", (token, range_key, comp_id, time.time()))
            self._db.commit()
        return token

    def range_for_token(self, token):
        if not token:
            return None
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM range_tokens WHERE token = ?", (token,)).fetchone()
        return dict(row) if row else None

    def token_for_range(self, range_key):
        with self._lock:
            row = self._db.execute(
                "SELECT token FROM range_tokens WHERE range_key = ?",
                (str(Path(range_key).resolve()),)).fetchone()
        return row["token"] if row else None

    # ---- retire ledger (a range reclaimed outside the run queue) ----

    def revoke_range_token(self, range_key):
        """A retired/destroyed range's portal must not keep pushing reset requests.

        Tokens were only ever replaced by a re-mint; an old portal kept the channel after its
        range was torn down, and its requests accumulated against a range nothing could act on.
        """
        with self._lock:
            self._db.execute("DELETE FROM range_tokens WHERE range_key = ?",
                             (str(Path(range_key).resolve()),))
            self._db.commit()

    def close_requests_for_range(self, range_key, status="failed"):
        """Resolve requests a now-dead range can never action (the team may ask again)."""
        with self._lock:
            cursor = self._db.execute(
                "UPDATE requests SET status = ? WHERE range_key = ? "
                "AND status IN ('pending', 'failed')",
                (status, str(Path(range_key).resolve())))
            self._db.commit()
            return cursor.rowcount

    def retire_range(self, range_key, comp_id, by):
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO range_retires (range_key, comp_id, by, created_ts) "
                "VALUES (?,?,?,?)", (str(Path(range_key).resolve()), comp_id, by, time.time()))
            self._db.commit()
        # Retirement closes the portal channel and its outstanding requests with it.
        self.unpublish_student_range(range_key)
        self.revoke_range_token(range_key)
        self.close_requests_for_range(range_key)
        return self.get_range_retire(range_key)

    def get_range_retire(self, range_key):
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM range_retires WHERE range_key = ?",
                (str(Path(range_key).resolve()),)).fetchone()
        return dict(row) if row else None

    def list_range_retires(self):
        with self._lock:
            rows = self._db.execute("SELECT * FROM range_retires").fetchall()
        return {r["range_key"]: dict(r) for r in rows}

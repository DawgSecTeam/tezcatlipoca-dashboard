"""Service configuration from the environment (.env loaded by service.py).

CLIs that run outside the service (`python3 -m dashboard.retention`, `dashboard.reclaim`)
must call `load_env()` first, or they read `<repo>/data` instead of the service's data dir —
which is how a bulk move can conclude "nothing to do" while 246 run dirs sit elsewhere.
"""

import contextlib
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_env():
    """Load `<repo>/.env` into this process without overriding an already-set variable."""
    from dotenv import load_dotenv
    env = REPO_ROOT / ".env"
    if env.exists():
        load_dotenv(env, override=False)
    return REPO_ROOT


@contextlib.contextmanager
def env_scope():
    """`load_env()` for a CLI: the process env is restored on exit.

    A CLI run inside a test process must not leak `.env` values (a real
    `TEZ_DASHBOARD_TOKENS` left in `os.environ` makes every later app fixture answer 401).
    """
    saved = dict(os.environ)
    load_env()
    try:
        yield REPO_ROOT
    finally:
        os.environ.clear()
        os.environ.update(saved)


def data_dir():
    return Path(os.environ.get("TEZ_DASHBOARD_DATA") or (Path(__file__).resolve().parents[1] / "data"))


def engine_repo_url():
    return os.environ.get("TEZ_ENGINE_REPO_URL") or "git@github.com:DawgSecTeam/tezcatlipoca.git"


def competitions_repo_url():
    return os.environ.get("TEZ_COMPETITIONS_REPO_URL") or "git@github.com:DawgSecTeam/tezcatlipoca-competitions.git"


def badauto_path():
    raw = os.environ.get("TEZ_BADAUTO_PATH")
    return Path(raw) if raw else None


def competitions_checkout():
    return data_dir() / "competitions"


def engine_checkout():
    return data_dir() / "engine"


def nakon_dir():
    return nakon_path() or (engine_checkout() / "vendor" / "nakon")


def nakon_path():
    raw = os.environ.get("TEZ_NAKON_PATH")
    return Path(raw) if raw else None


def engine_env_file():
    raw = os.environ.get("TEZ_ENGINE_ENV_FILE")
    return Path(raw) if raw else None


def engine_proxmox_file():
    raw = os.environ.get("TEZ_ENGINE_PROXMOX_FILE")
    return Path(raw) if raw else None


def engine_config_file():
    """The engine's native profile (v0.3.0's `tezcatlipoca.toml`), copied into every worktree.

    Optional: `TEZ_ENGINE_ENV_FILE`'s `.env` already carries every key under its legacy
    name, which v0.3.0's estate/config.py still resolves. A profile is the new surface (and
    the place a per-node `TEZ_CONFIG` split lands), so give the operator a way to use it
    without hand-copying into a throwaway checkout."""
    raw = os.environ.get("TEZ_ENGINE_CONFIG_FILE")
    return Path(raw) if raw else None


def default_engine_ref():
    """The tezcatlipoca revision a run pins when the submit names no ref.

    `main` is the integration branch: the v0.3.0 estate release is fully contained in it
    (terraform is gone, a range's state is `estate-state.json`) and the fixes landed since
    are not. Pin a SHA for an event, or another branch, with TEZ_ENGINE_REF."""
    return os.environ.get("TEZ_ENGINE_REF") or "main"


def tokens():
    # client-name=token pairs; the token is what authenticates, the name labels it for audit.
    # A malformed pair is an error, never a silent drop: dropping every pair used to leave an
    # empty token set, which read as "no auth configured" and served the whole API open.
    out = {}
    for pair in (os.environ.get("TEZ_DASHBOARD_TOKENS") or "").split(","):
        if not pair.strip():
            continue
        name, sep, token = pair.partition("=")
        name, token = name.strip(), token.strip()
        if not sep or not name or not token:
            raise ValueError(
                f"TEZ_DASHBOARD_TOKENS has a malformed entry {pair.strip()!r}: "
                f"expected comma-separated client-name=token pairs")
        out[token] = name
    return out


def allow_unauthenticated():
    """Local-dev escape hatch for an empty token set. Never set it on a shared network."""
    return os.environ.get("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED") == "1"


def tls_files():
    """Optional TLS for the dashboard listener: both cert and key, or neither."""
    cert = (os.environ.get("TEZ_DASHBOARD_TLS_CERT") or "").strip()
    key = (os.environ.get("TEZ_DASHBOARD_TLS_KEY") or "").strip()
    if not cert and not key:
        return None
    if not cert or not key:
        raise ValueError("set both TEZ_DASHBOARD_TLS_CERT and TEZ_DASHBOARD_TLS_KEY "
                         "(or neither) — a listener cannot serve TLS with half a pair")
    return {"ssl_certfile": cert, "ssl_keyfile": key}


def host():
    return os.environ.get("TEZ_DASHBOARD_HOST") or "127.0.0.1"


def port():
    return int(os.environ.get("TEZ_DASHBOARD_PORT") or "8787")


def student_portal_host():
    return os.environ.get("TEZ_STUDENT_PORTAL_HOST", "").strip().lower()


def student_portal_bind():
    return os.environ.get("TEZ_STUDENT_PORTAL_BIND") or "127.0.0.1"


def student_portal_port():
    return int(os.environ.get("TEZ_STUDENT_PORTAL_PORT", "8660"))


def public_url():
    """The base URL a DEPLOYED PORTAL (on an engine VM) reaches this service at.

    Only what TEZ_PUBLIC_URL says is passed to the portal (TEZ_OPS_URL): a defaulted
    127.0.0.1 or 0.0.0.0 would wire a channel the portal can never deliver on."""
    return os.environ.get("TEZ_PUBLIC_URL") or ""


def opencode_bin():
    """The directory holding `opencode`, prepended to the driver child's PATH.

    The drivers run as children of this service, so the harness's blue cycles inherit the
    SERVICE's PATH — and a systemd unit's PATH is `/usr/local/bin:/usr/bin`, where a
    user-installed `opencode` (default `~/.opencode/bin`, installed by opencode's own
    installer, not by a package manager) simply is not. Absent it, every blue cycle execs
    `opencode`, fails rc=127, and the run silently degrades to watchdog-only defense
    (measured: all 23 cycles of one run). `TEZ_OPENCODE_BIN` overrides; empty means the
    lookup is left alone.
    """
    raw = os.environ.get("TEZ_OPENCODE_BIN")
    if raw is not None:
        return raw
    default = Path.home() / ".opencode" / "bin"
    return str(default) if default.is_dir() else ""


def user_bin():
    """The user's ~/.local/bin, when it exists: where user-space tool installs live on a run
    host with no sudo (sshpass here — Windows boxes are reached over password auth and it is
    not a package the service can install for itself)."""
    default = Path.home() / ".local" / "bin"
    return str(default) if default.is_dir() else ""


def driver_path():
    """PATH for a driver child process: user-space tool dirs prepended to the service's own."""
    base = os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"
    parts = [p for p in (opencode_bin(), user_bin()) if p and p not in base.split(":")]
    # a duplicate between the two prepends would be harmless but noisy in a run's provenance
    seen, prepend = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            prepend.append(p)
    return ":".join(prepend + [base]) if prepend else base


def shutdown_grace_seconds():
    """How long uvicorn may wait for open streams before closing them on SIGTERM.

    The SSE/log views keep a response open for the life of a page. A default unbounded
    graceful stop waits on them until systemd's timeout, then aborts the interpreter
    (journal: `Main process exited, code=dumped, status=6/ABRT`)."""
    try:
        return max(1, int(os.environ.get("TEZ_DASHBOARD_SHUTDOWN_GRACE") or "10"))
    except ValueError:
        return 10

"""Refuse to run the suite under the wrong interpreter, once, with the fix in the message.

`RunManager.submit` correctly refuses when the interpreter cannot import the engine driver
deps (`dashboard/runner.py:missing_driver_deps`). Run the suite with a bare `python3` on a
host whose service deps live in `.venv` and that refusal fires inside 21 lifecycle tests —
each failing with "the service interpreter cannot import websocket", which reads like a
code break rather than the environment mistake it is. Fail here instead.
"""

import os
import sys

import pytest

from dashboard.runner import missing_driver_deps

# The suite predates F-066's fail-closed default: many fixtures build the app with no
# TEZ_DASHBOARD_TOKENS and expect open access. That is exactly the dev mode the explicit
# flag names; tests that exercise the fail-closed path delete this variable themselves.
os.environ.setdefault("TEZ_DASHBOARD_ALLOW_UNAUTHENTICATED", "1")

_missing = missing_driver_deps()
if _missing:
    pytest.exit(
        "\n\nThe dashboard test suite must run under the service venv.\n"
        f"  current interpreter : {sys.executable}\n"
        f"  missing driver deps : {', '.join(_missing)}\n"
        "\nRun:\n"
        "  .venv/bin/pip install -r requirements.txt -r requirements-dev.txt\n"
        "  .venv/bin/python -m pytest tests -q\n",
        returncode=2,
    )

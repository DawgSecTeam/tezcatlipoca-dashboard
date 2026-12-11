#!/usr/bin/env python3
"""tezcatlipoca-dashboard service entrypoint."""

import logging
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

from dashboard import config  # noqa: E402
from dashboard.logging_setup import configure as configure_logging  # noqa: E402

if config.engine_env_file():  # TEZ_* for the templates/nodes endpoints
    load_dotenv(config.engine_env_file())

configure_logging()

import uvicorn  # noqa: E402

from dashboard.app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    # A run holds an open log/event stream; without a bounded graceful timeout a service
    # stop waits on that stream, times out, and aborts the interpreter (status=6 in the
    # journal on every restart). Ten seconds finishes in-flight requests and still fits
    # inside systemd's default stop window.
    options = {"host": config.host(), "port": config.port(),
               "timeout_graceful_shutdown": config.shutdown_grace_seconds()}
    tls = config.tls_files()
    if tls:
        options.update(tls)
    else:
        # Documented, visible-at-startup warning: the bearer tokens and run logs cross the
        # management LAN in the clear unless TLS is terminated here (F-072).
        logging.getLogger(__name__).warning(
            "serving the dashboard over plaintext HTTP: bearer tokens and run logs are not "
            "encrypted. Set TEZ_DASHBOARD_TLS_CERT and TEZ_DASHBOARD_TLS_KEY (both) to "
            "enable TLS, or keep the listener on a private, tunnel-terminated network.")
    student_port = config.student_portal_port()
    if not 0 < student_port < 65536 or student_port == config.port():
        raise SystemExit("The student portal needs a distinct port")

    async def listeners(scope, receive, send):
        # The socket address comes from uvicorn, independently of Host and forwarded headers.
        target = app.state.student_app if (scope.get("server") or (None, None))[1] == student_port else app
        await target(scope, receive, send)

    server = uvicorn.Server(uvicorn.Config(listeners, **options))
    public = uvicorn.Config(app.state.student_app, host=config.student_portal_bind(), port=student_port)
    with server.config.bind_socket() as private_socket, public.bind_socket() as student_socket:
        server.run(sockets=[private_socket, student_socket])

"""Bearer-token auth for the data APIs (tokens configured via TEZ_DASHBOARD_TOKENS).

Only /api and /mcp require a token: the SPA shell and its assets are public so the app can
load and ask for one — its data calls are the protected surface."""

import logging
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from dashboard import config

log = logging.getLogger(__name__)


class BearerAuth(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path == "/api/health" or path.startswith("/api/ops") \
                or not (path.startswith("/api") or path.startswith("/mcp")):
            return await call_next(request)
        tokens = config.tokens()
        if not tokens:
            if config.allow_unauthenticated():
                request.state.client_name = "unauthenticated"
                return await call_next(request)  # explicit dev mode, never a silent default
            # Fail closed: an empty token set used to mean "no auth" (F-066). create_app
            # refuses to start in this state; this is the request-level backstop.
            log.error("refusing %s %s: no dashboard tokens configured", request.method, path)
            return JSONResponse({"detail": "dashboard auth is not configured"},
                                status_code=401)
        supplied = (request.headers.get("authorization") or "").removeprefix("Bearer ").strip()
        for token, name in tokens.items():
            if supplied and secrets.compare_digest(supplied, token):
                request.state.client_name = name
                # Attribution for the audit trail: which labeled client submitted/read what.
                log.info("authorized %s %s for client %r", request.method, path, name)
                return await call_next(request)
        # Never log the supplied value: a mistyped token is still a credential.
        log.warning("unauthorized %s %s from %s", request.method, path,
                    request.client.host if request.client else "?")
        return JSONResponse({"detail": "unauthorized"}, status_code=401)

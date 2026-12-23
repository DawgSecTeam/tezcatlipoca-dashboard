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
                return await call_next(request)
            log.error("refusing %s %s: no dashboard tokens configured", request.method, path)
            return JSONResponse({"detail": "dashboard auth is not configured"},
                                status_code=401)
        scheme, _, credential = (request.headers.get("authorization") or "").partition(" ")
        supplied = credential.strip() if scheme.lower() == "bearer" else ""
        for token, name in tokens.items():
            if supplied and secrets.compare_digest(supplied, token):
                request.state.client_name = name
                log.info("authorized %s %s for client %r", request.method, path, name)
                return await call_next(request)
        log.warning("unauthorized %s %s from %s", request.method, path,
                    request.client.host if request.client else "?")
        return JSONResponse({"detail": "unauthorized"}, status_code=401)

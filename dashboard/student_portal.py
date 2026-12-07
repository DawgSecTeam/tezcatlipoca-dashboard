"""Public, event-scoped student traffic and the private publication controls."""

import asyncio
import html
import ipaddress
import re
import secrets
from contextlib import suppress
from http.cookies import SimpleCookie
from urllib.parse import quote

import asyncssh
import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from dashboard import config, estate
from dashboard.ranges import build_ranges

POSTS = {"api/login", "api/logout", "api/console", "api/requests"}
GETS = {"", "packet", "healthz", "api/me", "api/packet", "api/requests"}
IO_ERRORS = (asyncssh.Error, httpx.HTTPError, OSError, TimeoutError)
ORIGIN_COOKIE = "tez_portal"
PUBLIC_COOKIE = "tez_student"


class PublicationBody(BaseModel):
    published: bool


class PortalTunnel:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.connection = None
        self.listener = None
        self.revoked = False

    async def url(self, origin):
        async with self.lock:
            if self.revoked:
                raise OSError("publication ended")
            if not self.connection or self.connection.is_closed():
                self.close()
                self.connection = await asyncssh.connect(
                    origin["host"], username=origin["user"], client_keys=[origin["key_path"]],
                    known_hosts=origin["known_hosts"], config=None, agent_path=None,
                    connect_timeout=10, keepalive_interval=15, keepalive_count_max=3)
                try:
                    self.listener = await self.connection.forward_local_port(
                        "127.0.0.1", 0, "127.0.0.1", 8443)
                    if self.revoked:
                        raise OSError("publication ended")
                except BaseException:
                    self.close()
                    raise
            return f"127.0.0.1:{self.listener.get_port()}"

    def revoke(self):
        self.revoked = True
        self.close()

    def close(self):
        if self.listener:
            self.listener.close()
        if self.connection:
            self.connection.close()
        self.listener = self.connection = None


def origin_for(state, run_id):
    origin = state.get("portal_origin") or {}
    key = state.get("portal_student_secret")
    if (state.get("run_id") == run_id and run_id and state.get("portal_up") and key
            and all(origin.get(k) for k in ("host", "user", "key_path", "known_hosts"))):
        return origin, key
    return None


def allow_path(method, path):
    if method == "POST":
        return path in POSTS
    return path in GETS or bool(re.fullmatch(
        r"assets/[a-zA-Z0-9_.-]+|console/(?!ws/)[^/]+/[^/]+", path)) and all(
            part not in (".", "..") for part in path.split("/"))


def register(private, store):
    public = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    private.state.student_app = public
    tunnels = {}
    publication_lock = asyncio.Lock()

    def live():
        result = {}
        for row in store.student_publications():
            origin = origin_for(estate.load_flat(row["range_key"]), row["run_id"])
            if origin:
                result[row["id"]] = (row, origin)
        for old in tunnels.keys() - result.keys():
            tunnels.pop(old).revoke()
        return result

    def published_view(row, available):
        return {"available": available, "published": bool(row),
                "url": f"https://{config.student_portal_host()}/event/{row['id']}/" if row and config.student_portal_host() else ""}

    def close_all():
        for tunnel in tunnels.values():
            tunnel.revoke()
        tunnels.clear()

    private.state.close_student_tunnels = close_all

    @private.get("/api/ranges/{range_id}/student-portal")
    def get_publication(range_id: str):
        rng = next((r for r in build_ranges(store) if r["id"] == range_id), None)
        if not rng:
            raise HTTPException(404, "no such range")
        state = estate.load_flat(rng["key"])
        row = next((p for p in store.student_publications()
                    if p["range_key"] == rng["key"] and p["run_id"] == state.get("run_id")), None)
        available = bool(config.student_portal_host() and rng["state"] == "live"
                         and origin_for(state, state.get("run_id")))
        return published_view(row, available)

    @private.put("/api/ranges/{range_id}/student-portal")
    async def set_publication(range_id: str, body: PublicationBody):
        async with publication_lock:
            rng = next((r for r in build_ranges(store) if r["id"] == range_id), None)
            if not rng:
                raise HTTPException(404, "no such range")
            range_key = rng["key"]
            if not body.published:
                store.unpublish_student_range(range_key)
                live()
                return get_publication(range_id)

            view = get_publication(range_id)
            if view["published"]:
                return view
            if not view["available"]:
                raise HTTPException(409, "this range has no publishable student portal")
            state = estate.load_flat(range_key)
            run_id = state.get("run_id")
            origin = origin_for(state, run_id)
            if not origin:
                raise HTTPException(409, "this range changed before publication")
            publication = secrets.token_hex(16)
            settings, key = origin
            tunnel = PortalTunnel()
            try:
                address = await tunnel.url(settings)
                async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
                    response = await client.get(f"http://{address}/healthz",
                                                headers=origin_headers(publication, key))
                    response.raise_for_status()
                    health = response.json()
            except (*IO_ERRORS, ValueError):
                raise HTTPException(502, "the range portal could not be authenticated") from None
            finally:
                tunnel.close()
            if not isinstance(health, dict) or health.get("student") is not True or health.get("run_id") != run_id:
                raise HTTPException(502, "the portal origin does not match this range")
            current = next((r for r in build_ranges(store) if r["key"] == range_key), None)
            if (not current or current["state"] != "live"
                    or origin_for(estate.load_flat(range_key), run_id) != origin):
                raise HTTPException(409, "this range changed before publication")
            row = store.publish_student_range(rng["comp_id"], range_key, run_id, publication,
                                              health.get("event_name") or rng["comp_id"])
            if not row:
                raise HTTPException(409, "unpublish the other range for this competition first")
            return published_view(row, True)

    def origin_headers(publication, key, request=None):
        headers = {"x-tez-student-event": publication, "x-tez-student-key": key,
                   "x-tez-student-origin": f"https://{config.student_portal_host()}"}
        if request is None:
            return headers
        ip = request.headers.get("cf-connecting-ip", "")
        with suppress(ValueError):
            headers["x-tez-student-ip"] = str(ipaddress.ip_address(ip))
        if "origin" in request.headers:
            headers["origin"] = request.headers["origin"]
        if cookie := request.cookies.get(PUBLIC_COOKIE):
            if re.fullmatch(r"[a-zA-Z0-9_./=+-]+", cookie):
                headers["cookie"] = f"{ORIGIN_COOKIE}={cookie}"
        return headers

    def public_host(request):
        host = config.student_portal_host()
        return bool(host and request.headers.get("host", "").lower() in (host, f"{host}:443"))

    def same_origin(request):
        return request.headers.get("origin") == f"https://{config.student_portal_host()}"

    @public.middleware("http")
    async def public_headers(request, call_next):
        if not public_host(request):
            return Response(status_code=404)
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "same-origin",
                                 "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"})
        return response

    @public.get("/", response_class=HTMLResponse)
    async def choose():
        options = "".join(
            f'<option value="{row["id"]}">{html.escape(row["title"])}</option>'
            for row, _origin in live().values())
        picker = (f'<form action="/event" method="get"><label for="competition">Competition</label>'
                  f'<select name="competition" id="competition" required><option value="">Choose a competition</option>'
                  f'{options}</select><button>Continue</button></form>'
                  if options else "<p>No competitions are published.</p>")
        return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Student portal</title>
<style>
  :root {{ color-scheme: light dark; font: 16px system-ui; color: CanvasText; background: Canvas }}
  main {{ max-width: 27rem; margin: 12vh auto 0; padding: 1.5rem }}
  h1 {{ margin: 0 0 1.5rem; letter-spacing: -.04em }}
  form {{ display: grid; gap: .75rem }}
  label {{ font-weight: 600 }}
  select, button {{ min-height: 2.75rem; border: 1px solid GrayText; border-radius: .5rem;
    background: Canvas; color: CanvasText; padding: .5rem .75rem; font: inherit }}
  button {{ justify-self: end; background: CanvasText; color: Canvas; font-weight: 600; cursor: pointer }}
</style>
<main><h1>Student portal</h1>{picker}</main></html>"""

    @public.get("/event")
    async def select(competition: str):
        if competition not in live():
            raise HTTPException(404, "this competition is no longer published")
        return RedirectResponse(f"/event/{competition}/", status_code=303)

    @public.api_route("/event/{publication}/{path:path}", methods=["GET", "POST"])
    async def proxy(request: Request, publication: str, path: str):
        entry = live().get(publication)
        if not entry or not allow_path(request.method, path):
            raise HTTPException(404, "not found")
        post = request.method == "POST"
        if post and not same_origin(request):
            raise HTTPException(403, "cross-origin request refused")
        _, (settings, key) = entry
        headers = origin_headers(publication, key, request)
        body = None
        if post:
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > 16384:
                    raise HTTPException(413, "request too large")
                body.extend(chunk)
            body = bytes(body)
            headers["content-type"] = "application/json"
        try:
            address = await tunnels.setdefault(publication, PortalTunnel()).url(settings)
            if publication not in live():
                raise HTTPException(404, "this competition is no longer published")
            async with httpx.AsyncClient(trust_env=False, timeout=15) as client:
                result = await client.request(request.method, f"http://{address}/{quote(path, safe='/')}",
                                              content=body, headers=headers)
        except IO_ERRORS:
            raise HTTPException(502, "the competition portal is unavailable") from None
        if publication not in live():
            raise HTTPException(404, "this competition is no longer published")
        if path == "healthz" and result.status_code == 200:
            return JSONResponse({"event_name": entry[0]["title"]})
        response = Response(result.content, status_code=result.status_code,
                            headers={"content-type": result.headers.get("content-type", "text/plain")})
        for raw in result.headers.get_list("set-cookie"):
            cookie = SimpleCookie(raw).get(ORIGIN_COOKIE)
            if cookie:
                response.set_cookie(PUBLIC_COOKIE, cookie.value or "",
                                    max_age=int(cookie["max-age"] or 0),
                                    path=f"/event/{publication}/", secure=True,
                                    httponly=True, samesite="lax")
        return response

    @public.websocket("/event/{publication}/console/ws/{relay}")
    async def console(websocket: WebSocket, publication: str, relay: str):
        entry = live().get(publication)
        if (not entry or not public_host(websocket) or not same_origin(websocket)
                or not re.fullmatch(r"[a-zA-Z0-9_-]+", relay)):
            await websocket.close(code=4403)
            return
        _, (settings, key) = entry
        tasks = []
        try:
            address = await tunnels.setdefault(publication, PortalTunnel()).url(settings)
            if publication not in live():
                await websocket.close(code=4403)
                return
            headers = origin_headers(publication, key, websocket)
            origin = headers.pop("origin")
            async with connect(f"ws://{address}/console/ws/{relay}", origin=origin,
                               additional_headers=headers, proxy=None, open_timeout=10,
                               close_timeout=2, max_size=16 * 1024 * 1024,
                               subprotocols=websocket.scope["subprotocols"] or None) as upstream:
                if publication not in live():
                    await websocket.close(code=4403)
                    return
                await websocket.accept(subprotocol=upstream.subprotocol)

                async def browser_to_origin():
                    while True:
                        message = await websocket.receive()
                        if message["type"] == "websocket.disconnect":
                            return
                        await upstream.send(message.get("bytes") if message.get("bytes") is not None else message["text"])

                async def origin_to_browser():
                    async for message in upstream:
                        if isinstance(message, bytes):
                            await websocket.send_bytes(message)
                        else:
                            await websocket.send_text(message)

                async def watch_publication():
                    while publication in live():
                        await asyncio.sleep(1)

                tasks = [asyncio.create_task(coro()) for coro in
                         (browser_to_origin, origin_to_browser, watch_publication)]
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
        except (WebSocketDisconnect, WebSocketException, *IO_ERRORS):
            pass
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            with suppress(RuntimeError, OSError, WebSocketDisconnect, ConnectionClosed):
                await websocket.close(code=4403 if publication not in live() else 1000)

"""Public, event-scoped student traffic and the private publication controls."""

import asyncio
import html
import ipaddress
import re
import secrets
from contextlib import suppress
from functools import lru_cache
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import quote, urlsplit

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
TOKENS_CSS = Path(__file__).resolve().parents[1] / "web" / "src" / "ui-kit" / "tokens.css"


@lru_cache(maxsize=1)
def _chooser_tokens() -> str:
    if not TOKENS_CSS.exists():
        return ""
    text = TOKENS_CSS.read_text(encoding="utf-8")
    blocks = re.findall(r":root(?:\[data-theme=dark\])?\s*\{[^}]*\}", text)
    return "\n".join(blocks)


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
        # F-67: `published` used to come from the row alone, so a range whose portal went
        # down (row still present, origin gone) kept reporting published=true with a URL
        # no student could reach. Publication is contingent on availability now, and the
        # URL is only reported while the portal is actually publishable.
        published = bool(row) and bool(available)
        host = config.student_portal_host()
        url = ""
        if published:
            url = (f"https://{host}/event/{row['id']}/" if host
                   else f"/event/{row['id']}/")
        return {"available": available, "published": published, "url": url}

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
        available = bool(rng["state"] == "live" and origin_for(state, state.get("run_id")))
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
            # F-67: the early return requires availability too — a publication row can
            # outlive its portal (the range went down after publishing), and re-asserting
            # published must 409 below instead of re-reporting a dead portal as live.
            if view["published"] and view["available"]:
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
                   "x-tez-student-origin": (request.headers.get("origin") if request else None)
                   or (f"https://{config.student_portal_host()}" if config.student_portal_host() else "")}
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

    def same_origin(request):
        # F-205: a MISSING Origin used to count as same-origin, so a state-changing POST
        # with no Origin header (and no CSRF token) was accepted. Browsers always send
        # Origin on cross-site POSTs and WebSocket handshakes; absence now means refuse.
        # (GETs never reach this check — only the POST proxy and the WS console call it.)
        origin = request.headers.get("origin")
        if not origin:
            return False
        parsed = urlsplit(origin)
        return parsed.scheme == "https" and parsed.netloc.lower() == request.headers.get("host", "").lower()

    @public.middleware("http")
    async def public_headers(request, call_next):
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "same-origin",
                                 "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"})
        return response

    @public.get("/", response_class=HTMLResponse)
    async def choose():
        options = "".join(
            f'<option value="{row["id"]}">{html.escape(row["title"])}</option>'
            for row, _origin in live().values())
        picker = (
            '<form action="/event" method="get" class="form">'
            '<label class="label" for="competition">Competition</label>'
            '<select class="field" name="competition" id="competition" required>'
            '<option value="">Choose a competition</option>'
            f'{options}</select>'
            '<div class="actions"><button class="btn btn-primary" type="submit">Continue</button></div>'
            '</form>'
            if options else '<p class="empty">No competitions are published right now.</p>')
        tokens = _chooser_tokens()
        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Student portal · tezcatlipoca</title>
<style>
{tokens}
  *, *::before, *::after {{ box-sizing: border-box; }}
  html, body {{ margin: 0; min-height: 100%; background: var(--bg, Canvas); color: var(--fg, CanvasText);
    font-family: 'Inter Variable', ui-sans-serif, system-ui, -apple-system, sans-serif;
    -webkit-font-smoothing: antialiased; transition: background-color .15s, color .15s; }}
  .shell {{ width: min(100%, 42rem); margin: 0 auto; padding: 1.5rem 1.25rem 3.5rem; }}
  .topbar {{ display: flex; align-items: center; justify-content: space-between; gap: 1rem;
    padding-bottom: .75rem; margin-bottom: 2.5rem; border-bottom: 1px solid var(--line, #e4e7ec); }}
  .brand {{ display: flex; align-items: center; gap: .5rem; font-size: .875rem; font-weight: 600;
    letter-spacing: -.01em; color: var(--fg, CanvasText); text-decoration: none; }}
  .head {{ margin-bottom: 1.5rem; }}
  h1 {{ margin: 0; font-family: 'Fraunces Variable', ui-serif, Georgia, serif; font-weight: 600;
    font-size: clamp(1.85rem, 4vw, 2.25rem); letter-spacing: -.02em; line-height: 1.15; }}
  .sub {{ margin: .45rem 0 0; font-size: .875rem; color: var(--muted, GrayText); }}
  .panel {{ border-radius: 20px; border: 1px solid var(--edge, #e2e5eb); background: var(--surface, Canvas);
    box-shadow: var(--shadow-float, none); padding: 1.5rem; }}
  .form {{ display: grid; gap: .75rem; }}
  .label {{ display: block; font-size: .6875rem; font-weight: 600; letter-spacing: .09em;
    text-transform: uppercase; color: var(--faint, GrayText); }}
  .field {{ width: 100%; min-height: 2.75rem; border-radius: 12px; border: 1px solid var(--edge, #e2e5eb);
    background: var(--sunken, Canvas); color: var(--fg, CanvasText); padding: .5rem .75rem;
    font: inherit; font-size: .875rem; }}
  .field:focus {{ outline: none; border-color: var(--accent, #0d7a6f); background: var(--surface, Canvas);
    box-shadow: 0 0 0 3px color-mix(in oklab, var(--accent, #0d7a6f) 20%, transparent); }}
  .actions {{ display: flex; justify-content: flex-end; padding-top: .5rem; }}
  .btn {{ display: inline-flex; align-items: center; justify-content: center; gap: .4rem;
    border-radius: 9999px; border: 1px solid var(--edge, #e2e5eb); background: var(--surface, Canvas);
    color: var(--fg, CanvasText); padding: .5rem 1.1rem; font: inherit; font-size: .875rem;
    font-weight: 500; cursor: pointer; transition: background-color .15s, border-color .15s, transform .15s; }}
  .btn:hover {{ transform: translateY(-1px); }}
  .btn-primary {{ border-color: transparent; background: var(--accent, #0d7a6f); color: var(--accent-fg, #fff);
    box-shadow: var(--shadow-tile, none); }}
  .btn-primary:hover {{ opacity: .92; }}
  .btn-icon {{ width: 2.25rem; height: 2.25rem; padding: 0; border-color: transparent; background: transparent;
    color: var(--muted, GrayText); box-shadow: none; }}
  .btn-icon:hover {{ transform: none; background: var(--sunken, Canvas); color: var(--fg, CanvasText); }}
  .empty {{ margin: 0; font-size: .875rem; color: var(--muted, GrayText); }}
</style>
<script>
(function(){{
  var KEY='tez-theme';
  function sys(){{ return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'; }}
  function pref(){{ try {{ var v=localStorage.getItem(KEY); return (v==='light'||v==='dark') ? v : 'system'; }} catch(e) {{ return 'system'; }} }}
  function apply(p){{
    var r = p === 'system' ? sys() : p;
    document.documentElement.dataset.theme = r;
    document.documentElement.dataset.themePref = p;
  }}
  apply(pref());
  window.__tezTheme = {{ KEY: KEY, sys: sys, pref: pref, apply: apply }};
}})();
</script>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <a class="brand" href="/">
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
        <circle cx="12" cy="12" r="10" fill="var(--fg, currentColor)" />
        <circle cx="12" cy="12" r="10" fill="none" stroke="var(--edge, currentColor)" stroke-width="1.2" opacity=".6" />
        <path d="M6.2 13.2A6 6 0 0 1 13.2 6.2" fill="none" stroke="var(--accent, #0d7a6f)" stroke-width="2.2" stroke-linecap="round" />
        <circle cx="15.6" cy="15.6" r="1.3" fill="var(--accent, #0d7a6f)" opacity=".55" />
      </svg>
      <span>tezcatlipoca</span>
    </a>
    <button id="theme-toggle" class="btn btn-icon" type="button" aria-label="Theme: System"></button>
  </header>
  <main>
    <div class="head">
      <h1>Student portal</h1>
      <p class="sub">Select your competition to sign in and reach your team&rsquo;s boxes.</p>
    </div>
    <section class="panel">{picker}</section>
  </main>
</div>
<script>
(function(){{
  var t = window.__tezTheme, btn = document.getElementById('theme-toggle');
  if (!t || !btn) return;
  var ORDER = ['system', 'light', 'dark'];
  var LABELS = {{ system: 'System', light: 'Light', dark: 'Dark' }};
  var ICONS = {{
    system: '<svg aria-hidden="true" viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="14" height="9.5" rx="1.5"/><path d="M7.5 16.5h5M10 13.5v3"/></svg>',
    light: '<svg aria-hidden="true" viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="10" cy="10" r="3.5"/><path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.3 4.3l1.4 1.4M14.3 14.3l1.4 1.4M4.3 15.7l1.4-1.4M14.3 5.7l1.4-1.4"/></svg>',
    dark: '<svg aria-hidden="true" viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M16 12.5A6.5 6.5 0 017.5 4a6.5 6.5 0 108.5 8.5z"/></svg>'
  }};
  function render(){{
    var p = t.pref(), next = ORDER[(ORDER.indexOf(p) + 1) % ORDER.length];
    var label = 'Theme: ' + LABELS[p] + ' (switch to ' + LABELS[next] + ')';
    btn.title = label; btn.setAttribute('aria-label', label); btn.innerHTML = ICONS[p];
  }}
  btn.addEventListener('click', function(){{
    var p = t.pref(), next = ORDER[(ORDER.indexOf(p) + 1) % ORDER.length];
    try {{ if (next === 'system') localStorage.removeItem(t.KEY); else localStorage.setItem(t.KEY, next); }} catch(e) {{}}
    t.apply(next); render();
  }});
  if (window.matchMedia) window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function(){{ if (t.pref() === 'system') t.apply('system'); }});
  window.addEventListener('storage', function(e){{ if (e.key === t.KEY || e.key === null) {{ t.apply(t.pref()); render(); }} }});
  render();
}})();
</script>
</body>
</html>"""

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
        if (not entry or not same_origin(websocket)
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

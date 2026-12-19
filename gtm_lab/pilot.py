"""Single-process, password-gated pilot. No visitor ever opens an operator database."""

import asyncio
import re
import secrets
import time
from collections import deque
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

from .adapters.models import offline
from .adapters.sqlite import SQLiteStore
from .bootstrap import load_plugin
from .harness import Harness
from .server import create_app
from .workspace.settings import SEED

TTL = 7200
MAX_VISITORS = 12
LOGIN = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in · GTM Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#171717;color:#fafafa;font:16px/1.5 system-ui;display:grid;min-height:100svh;place-items:center}
main{width:min(86vw,390px);padding:40px 0}b{color:#ff9669;font-weight:550}
h1{font-size:38px;letter-spacing:-.05em;line-height:1.1;margin:14px 0}p{color:#bbb;margin:0 0 28px}
input,button{font:inherit;padding:12px 15px;border-radius:9px;width:100%;margin-top:9px}
input{border:1px solid #777;background:#222;color:white}button{border:none;background:#ff6937;color:#151515;font-weight:600;margin:16px 0;cursor:pointer}
small{color:#bbb}strong{display:block;margin:16px 0;color:#ffb79a}
</style><main><b>GTM Lab · Private demo</b><h1>AI visibility scan</h1>
<p>Explore the Grind case with recorded shopper answers and an offline analyst.</p>
<form method="post" action="/login"><label>Demo password<input type="password" name="password" autocomplete="current-password" required maxlength="256"></label>
ERROR<button>Sign in</button></form><small>Your temporary workspace resets after two hours or when you sign out. Use only fictional or public information.</small></main></html>"""


@dataclass
class Visit:
    app: FastAPI
    directory: TemporaryDirectory
    expires: float
    active: int = 0
    closed: bool = False

    def close(self):
        self.closed = True
        if not self.active:
            self.directory.cleanup()


def check_origin(origin):
    parsed = urlsplit(origin)
    secure = parsed.scheme == "https"
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or not (
            secure or (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost"))
        )
        or origin != f"{parsed.scheme}://{parsed.netloc}"
        or "*" in origin
        or parsed.port == 0
    ):
        raise ValueError("Set an exact HTTPS origin or use HTTP on loopback only.")
    return parsed


async def form_value(request, name):
    if request.headers.get("content-type") != "application/x-www-form-urlencoded":
        raise HTTPException(415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413)
        body.extend(chunk)
    try:
        fields = parse_qs(body.decode(), max_num_fields=1, errors="strict")
    except ValueError:
        raise HTTPException(400) from None
    return fields.get(name, [""])[0]


def visitor_gate(origin, parsed, lifespan, expire=None, *, hosted=False):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def perimeter(request: Request, call_next):
        if expire:
            expire()
        if request.headers.getlist("host") != [parsed.netloc]:
            response = PlainTextResponse("Invalid host", 400)
        elif request.method != "GET" and request.headers.getlist("origin") != [origin]:
            response = PlainTextResponse("Invalid origin", 403)
        elif request.headers.get("x-serpapi-key") or (
            (
                request.headers.getlist("authorization")
                or request.headers.getlist("x-gtm-connection")
            )
            and not (
                hosted
                and request.method == "POST"
                and re.fullmatch(
                    r"/api/projects/[^/]+/(?:chats/[^/]+/[0-9a-fA-F-]{36}|evidence)",
                    request.url.path,
                )
            )
        ):
            response = PlainTextResponse("Credentials unavailable for this action", 403)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers["X-Content-Type-Options"] = "nosniff"
        if "Content-Security-Policy" not in response.headers:
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
            )
        return response

    return app


def pilot_app(origin: str, password: str, *, clock=time.monotonic):
    parsed = check_origin(origin)
    secure = parsed.scheme == "https"
    if not 16 <= len(password.strip()) <= 256 or len(set(password)) < 6:
        raise ValueError("Set GTM_DEMO_PASSWORD to a random secret of at least 16 characters.")
    secret = password.encode()
    cookie = "__Host-gtm_visit" if secure else "gtm_local_visit"
    sessions: dict[str, Visit] = {}
    failures: deque[float] = deque()

    def expire():
        for token, visit in list(sessions.items()):
            if visit.expires <= clock():
                sessions.pop(token).close()

    async def reap():
        while True:
            await asyncio.sleep(60)
            expire()

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(reap())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            for visit in sessions.values():
                visit.close()
            sessions.clear()

    app = visitor_gate(origin, parsed, lifespan, expire)

    def form(message="", status=200):
        return HTMLResponse(
            LOGIN.replace("ERROR", f'<strong role="alert">{message}</strong>' if message else ""),
            status,
        )

    @app.get("/login")
    def login():
        return form()

    @app.post("/login")
    async def enter(request: Request):
        supplied = await form_value(request, "password")
        while failures and failures[0] <= clock() - 60:
            failures.popleft()
        if len(failures) >= 10:
            return form("Please try again in a minute.", 429)
        if not secrets.compare_digest(supplied.encode(), secret):
            failures.append(clock())
            return form("Check your demo password.", 401)
        old = sessions.pop(request.cookies.get(cookie, ""), None)
        if old:
            old.close()
        if len(sessions) >= MAX_VISITORS:
            return form("The demo is busy. Please try later.", 503)
        directory = TemporaryDirectory(prefix="gtm-visitor-")
        store = SQLiteStore(Path(directory.name) / "visit.sqlite", seed=SEED)
        harness = Harness(load_plugin(store), store, offline)
        token = secrets.token_urlsafe(32)
        sessions[token] = Visit(create_app(harness, pilot_origin=origin), directory, clock() + TTL)
        response = RedirectResponse("/?lead=shortlist", 303)
        response.set_cookie(
            cookie, token, secure=secure, httponly=True, samesite="strict", max_age=TTL
        )
        return response

    @app.post("/logout")
    async def leave(request: Request):
        visit = sessions.pop(request.cookies.get(cookie, ""), None)
        if visit:
            visit.close()
        response = RedirectResponse("/login", 303)
        response.delete_cookie(cookie, secure=secure, httponly=True, samesite="strict")
        return response

    async def workspace(scope, receive, send):
        if scope["type"] != "http":
            await send({"type": "websocket.close", "code": 1008})
            return
        request = Request(scope)
        visit = sessions.get(request.cookies.get(cookie, ""))
        if not visit or visit.expires <= clock():
            response = (
                RedirectResponse("/login", 303)
                if request.method == "GET" and request.url.path == "/"
                else PlainTextResponse("Sign in to the demo", 401)
            )
            await response(scope, receive, send)
            return
        visit.active += 1
        try:
            await visit.app({**scope, "scheme": parsed.scheme}, receive, send)
        finally:
            visit.active -= 1
            if visit.closed and not visit.active:
                visit.close()

    app.mount("/", workspace)
    return app

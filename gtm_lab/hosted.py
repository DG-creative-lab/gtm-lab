"""Invitation-only service. Storage and login survive independent app restarts."""

import os
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

import psycopg
from fastapi import Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from psycopg_pool import PoolTimeout
from starlette.concurrency import run_in_threadpool

from .adapters.models import offline
from .adapters.openrouter import CALLBACK, Connections, callback
from .adapters.postgres import PostgresStore, pool
from .bootstrap import default_plugin
from .harness import Harness
from .pilot import LOGIN, TTL, check_origin, form_value, visitor_gate
from .server import create_app
from .workspace import access

SIGN_IN = LOGIN.replace("Demo password", "Personal access code").replace(
    "Your temporary workspace resets after two hours or when you sign out.",
    "Your projects and chats are saved. Sign in again with the same code after two hours. Keep your code private.",
)


def page_token(token):
    return access.digest("page:" + token).hex()


def hosted_app(origin, dsn):
    parsed = check_origin(origin)
    secure = parsed.scheme == "https"
    cookie = "__Host-gtm_reviewer" if secure else "gtm_local_reviewer"
    connections = pool(dsn)
    router = Connections()
    index = (Path(__file__).parents[1] / "frontend/dist/index.html").read_text(encoding="utf-8")

    @lru_cache(maxsize=12)
    def application(workspace):
        store = PostgresStore(connections, workspace)
        return create_app(
            Harness(default_plugin(), store, offline),
            pilot_origin=origin,
            hosted=True,
            router=router,
        )

    @asynccontextmanager
    async def lifespan(app):
        connections.open()
        try:
            await run_in_threadpool(access.migrate, connections)
            yield
        finally:
            application.cache_clear()
            await run_in_threadpool(connections.close)

    app = visitor_gate(origin, parsed, lifespan, hosted=True)
    app.get(CALLBACK)(callback)

    @app.exception_handler(psycopg.Error)
    @app.exception_handler(PoolTimeout)
    async def unavailable(request, exc):
        return PlainTextResponse("Workspace unavailable. Please try again shortly.", 503)

    @app.get("/login")
    async def login():
        return HTMLResponse(SIGN_IN.replace("ERROR", ""))

    @app.post("/login")
    async def enter(request: Request):
        supplied = await form_value(request, "password")
        status, token = await run_in_threadpool(
            access.enter, connections, supplied, request.cookies.get(cookie, "")
        )
        if not token:
            message = (
                "Please try again in a minute." if status == 429 else "Check your access code."
            )
            return HTMLResponse(
                SIGN_IN.replace("ERROR", f"<strong role='alert'>{message}</strong>"), status
            )
        router.forget(page_token(request.cookies.get(cookie, "")))
        response = RedirectResponse("/?lead=shortlist", 303)
        response.set_cookie(
            cookie, token, secure=secure, httponly=True, samesite="strict", max_age=TTL
        )
        return response

    @app.post("/logout")
    async def leave(request: Request):
        token = request.cookies.get(cookie, "")
        if not token or await form_value(request, "page") != page_token(token):
            return PlainTextResponse("Reopen your workspace", 401)
        await run_in_threadpool(access.leave, connections, token)
        router.forget(page_token(token))
        # Revocation invalidates this token. A delayed cookie deletion could erase a newer login.
        return RedirectResponse("/login", 303)

    async def workspace(scope, receive, send):
        if scope["type"] != "http":
            await send({"type": "websocket.close", "code": 1008})
            return
        request = Request(scope)
        token = request.cookies.get(cookie, "")
        owner = await run_in_threadpool(access.resolve, connections, token)
        entry = request.method == "GET" and request.url.path in {"/", "/index.html"}
        if owner is None:
            response = (
                RedirectResponse("/login", 303) if entry else PlainTextResponse("Sign in", 401)
            )
        else:
            # Bind API requests to the signed-in page. A tab left open across an
            # account change must never read or submit data as the next reviewer.
            page = page_token(token)
            if entry:
                response = HTMLResponse(
                    index.replace("</head>", f'<meta name="gtm-page" content="{page}"></head>')
                )
                response.headers["Content-Security-Policy"] = (
                    "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
                )
            elif (
                request.method != "GET" or request.url.path.startswith("/api/")
            ) and request.headers.getlist("x-gtm-page") != [page]:
                response = PlainTextResponse("Reopen your workspace", 401)
            else:
                inner = application(owner)
                await inner({**scope, "scheme": parsed.scheme, "gtm_page": page}, receive, send)
                return
        await response(scope, receive, send)

    app.mount("/", workspace)
    return app


def command(args):
    dsn = os.environ.get("GTM_DATABASE_URL", "")
    try:
        if args.action == "serve":
            import uvicorn

            port = args.port or int(os.environ.get("PORT", "8780"))
            origin = (
                os.environ.get("GTM_ORIGIN")
                or os.environ.get("RENDER_EXTERNAL_URL")
                or f"http://127.0.0.1:{port}"
            )
            if args.host != "127.0.0.1" and not origin.startswith("https://"):
                raise ValueError("Set GTM_ORIGIN to the exact HTTPS origin behind the proxy.")
            app = hosted_app(origin, dsn)
            uvicorn.run(app, host=args.host, port=port, proxy_headers=False, access_log=False)
            return
        with pool(dsn) as connections:
            access.migrate(connections)
            if args.action != "migrate":
                code = access.manage(connections, args.action, args.alias)
                if code:
                    print(code)
    except (psycopg.Error, PoolTimeout):
        raise ValueError(
            "Hosted database unavailable. Check the connection and migration."
        ) from None

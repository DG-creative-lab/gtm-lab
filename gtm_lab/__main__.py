"""Composition root for an offline browser workspace and opt-in private CLI."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

from .adapters.models import offline
from .adapters.sqlite import Conflict, SQLiteStore
from .bootstrap import load_plugin
from .harness import Harness
from .harness.ports import Question
from .plugins.ai_visibility.experiments.trial import shopper_pair
from .workspace.settings import SEED, default_database


def main():
    parser = argparse.ArgumentParser(prog="python -m gtm_lab")
    parser.add_argument("--db", type=Path, default=default_database())
    parser.add_argument("--project", help="Use a saved project ID")
    sub = parser.add_subparsers(dest="cmd", required=True)
    pilot = sub.add_parser("pilot", help="Password-protected offline visitor demo")
    pilot.add_argument("--port", type=int, default=8780)
    pilot.add_argument("--origin", help="Exact public HTTPS origin behind a TLS reverse proxy")
    pilot.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    hosted = sub.add_parser("hosted", help="Private PostgreSQL reviewer workspaces")
    actions = hosted.add_subparsers(dest="action", required=True)
    actions.add_parser("migrate")
    for action in ("invite", "revoke", "rotate", "purge"):
        admin = actions.add_parser(action)
        admin.add_argument("alias")
    web = actions.add_parser("serve")
    web.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    web.add_argument("--port", type=int, default=None)
    serve = sub.add_parser("serve")
    serve.add_argument(
        "--personal", action="store_true", help="Allow explicitly selected local OpenAI requests"
    )
    serve.add_argument("--port", type=int, default=8773)
    for name in ("ask", "pair"):
        p = sub.add_parser(name)
        if name == "ask":
            p.add_argument("text")
        else:
            p.add_argument("--depth", default="summary", help="Evidence level index, starting at 0")
        p.add_argument("--case", default="")
        p.add_argument("--provider", choices=["openai", "openrouter"], required=name == "pair")
        p.add_argument("--allow-paid", action="store_true")
        p.add_argument("--operation")
    sub.add_parser("import-serp").add_argument("file", type=Path)
    sub.add_parser("history")
    args = parser.parse_args()
    if args.cmd == "hosted":
        try:
            from .hosted import command
        except ModuleNotFoundError as exc:
            if exc.name not in {"psycopg", "psycopg_pool"}:
                raise
            parser.error("Install the hosted extra with uv sync --locked --extra hosted.")
        try:
            return command(args)
        except ValueError as exc:
            parser.error(str(exc))
    if args.cmd == "pilot":
        import uvicorn

        from .pilot import pilot_app

        origin = args.origin or f"http://127.0.0.1:{args.port}"
        if args.host != "127.0.0.1" and not origin.startswith("https://"):
            parser.error(
                "A non-loopback pilot requires an HTTPS --origin and private proxy network."
            )
        try:
            app = pilot_app(origin, os.environ.get("GTM_DEMO_PASSWORD", ""))
        except ValueError as exc:
            parser.error(str(exc))
        uvicorn.run(app, host=args.host, port=args.port, proxy_headers=False, access_log=False)
        return
    store = SQLiteStore(args.db, seed=SEED)
    if args.project and args.project != store.default_project:
        if args.cmd == "serve":
            parser.error("Choose the project in the browser")
        try:
            store = store.scoped(args.project)
        except LookupError:
            parser.error("Unknown project")
        store = store.scoped(args.project, store.cli_chat())
    plugin = load_plugin(store)
    harness = Harness(plugin, store, offline)
    if args.cmd == "serve":
        import uvicorn

        from .server import create_app

        uvicorn.run(
            create_app(harness, personal=args.personal),
            host="127.0.0.1",
            port=args.port,
            proxy_headers=False,
            access_log=False,
        )
        return
    if args.cmd == "history":
        output = store.history()
    elif args.cmd == "import-serp":
        from .adapters.serp import parse_serpapi

        item = parse_serpapi(args.file)
        output = {"inserted": store.add(item), "origin": item["origin"], "slot": item["slot"]}
    else:
        args.case = plugin.study.case_for(args.case)
        model = None
        if args.provider:
            if not args.allow_paid or not args.operation:
                parser.error(
                    "Live runs require --allow-paid and a unique --operation ID. Reuse that ID to replay."
                )
            from .adapters.models import live

            try:
                model = live(args.provider)
            except KeyError:
                parser.error("Requested provider has no local configuration")
        key = args.operation or str(uuid4())
        if args.cmd == "pair":
            levels = {"summary": 0, "listing": 1, "guide": 2}
            depth = levels[args.depth] if args.depth in levels else int(args.depth)
            output = asyncio.run(
                shopper_pair(store, key, args.case, depth, model, study=plugin.study)
            )
        else:
            output = asyncio.run(harness.ask(key, Question(text=args.text, case=args.case), model))
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if isinstance(output, dict) and output.get("status") == "incomplete":
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (Conflict, ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        raise SystemExit(
            f"Command not completed ({type(exc).__name__}). Check the file, operation ID and configuration."
        ) from None

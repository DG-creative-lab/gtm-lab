"""Browser check on an extracted visitor package, including a full Python restart."""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from test_hosted import DSN, reviewers

ROOT = Path(__file__).resolve().parents[1]


# Stub only the external boundaries in the child serving the first browser session.
# The second launch uses the unmodified package and checks restart behaviour.
WITH_PROVIDERS = """
import asyncio
import json
import runpy
from gtm_lab import server
from gtm_lab.adapters import openrouter
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from gtm_lab.adapters.postgres import PostgresStore

async def exchange(code, verifier):
    assert code == "approved" and len(verifier) == 43
    return "sk-or-v1-" + "b" * 64

def live(route, *, key):
    expected = {"openai": "sk-" + "a" * 32, "openrouter": "sk-or-v1-" + "b" * 64}
    assert key == expected[route]
    steps = iter(["case_destination", None])

    async def stream(messages, info):
        tool = next(steps)
        if info.output_tools:
            if tool:
                yield {0: DeltaToolCall(name="case_decision", json_args="{}")}
                return
            payload = json.dumps({
                "decision": {
                    "next_step": "obtain_url",
                    "pairs": 6,
                    "proposed_decaf_fails": "stop",
                    "regular_house_fails": "stop",
                    "shared_only_misses_once": "human_review",
                    "missing_without_failure": "inconclusive",
                    "all_pass": "hold",
                    "publish_now": False,
                },
                "explanation": "The saved buy link pointed to regular House.",
            })
            split = payload.index(" pointed")
            yield {0: DeltaToolCall(name="submit_answer", json_args=payload[:split])}
            await asyncio.sleep(0.55)
            yield {0: DeltaToolCall(json_args=payload[split:])}
            return
        if tool:
            yield {0: DeltaToolCall(name=tool, json_args="{}")}
        else:
            yield "The saved buy link"
            await asyncio.sleep(0.55)
            yield " pointed to regular House."
            if route == "openai":
                yield " Stop if either link fails in staging."

    return FunctionModel(stream_function=stream)

save = PostgresStore.finish
openai_results = 0
selected_procedure_results = 0

def finish(self, operation, result):
    global openai_results, selected_procedure_results
    if result.get("procedure_match") == "selected":
        selected_procedure_results += 1
        if selected_procedure_results == 1:
            raise OSError("Simulated selected procedure save failure")
    if result.get("route") == "openai":
        openai_results += 1
        if openai_results == 2:
            raise OSError("Simulated result save failure")
    return save(self, operation, result)

async def web_search(key,prompt):
    assert key == "sk-or-v1-" + "b" * 64
    assert "policy-marker-541" not in prompt
    assert "marker-540" not in prompt
    if "Field" in prompt:
        assert "binoculars" in prompt and "Ireland" in prompt
        return {"sources":["https://example.com/products/field"]}
    assert "Field" not in prompt
    return {
        "text": "See [the retailer](https://example.com/offer(v2)/Field) for details.",
        "model": "test", "engine": "Exa", "searches": 1, "sources": ["https://example.com/optics"],
    }

from gtm_lab.adapters import public_pages

def page(url):
    assert url == "https://example.com/products/field"
    return "<title>Field binoculars</title><h1>Field binoculars</h1>Weight 225 g"

async def assess(key,skill,facts,schema):
    assert "policy-marker-541" not in str(facts)
    assert "marker-540" not in str(facts) and facts["product"] == {"brand":"Field","item":"Field binoculars","market":"Ireland"}
    assert len(facts["page_checks"])==1
    return {"first":"","answer_quote":"","explanation":"No explicit first pick.","gap":"No product was named.","alternative":"Incomplete search results","hypothesis":"Listing specifications influence inclusion.","test":"Hold product cards fixed and vary only weight disclosure.","metric":"Share of mentions","falsifier":"No difference between arms","checks":[{"source":"F1","role":"target","quote":"Weight 225 g","finding":"Weight is listed."}]}

public_pages.fetch=page
server.web_experiment.assess=assess
server.web_experiment.search = web_search
openrouter.exchange = exchange
server.live = live
PostgresStore.finish = finish
runpy.run_module("gtm_lab", run_name="__main__")
"""


@contextmanager
def service(port, *, providers=False):
    base = f"http://127.0.0.1:{port}"
    env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR", "LANG") if key in os.environ}
    env.update(GTM_DATABASE_URL=DSN, GTM_ORIGIN=base)
    app = ["-c", WITH_PROVIDERS] if providers else ["-m", "gtm_lab"]
    process = subprocess.Popen(
        [sys.executable, *app, "hosted", "serve", "--port", str(port)],
        cwd=ROOT / ".local/hosted",
        env=env,
    )
    try:
        for _ in range(150):
            if process.poll() is not None:
                raise RuntimeError("Hosted service exited early")
            try:
                with urlopen(base + "/login", timeout=2) as r:
                    assert r.status == 200
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Server did not start")
        yield base
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_browser_restart():
    with reviewers() as (_, _, codes):
        exercise_restart(codes)


def exercise_restart(codes):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with subprocess.Popen(
        ["node", "hosted.test.mjs"],
        cwd=ROOT / "frontend",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as browser:
        try:
            with service(port, providers=True) as base:
                print(json.dumps({"base": base, "codes": codes}), file=browser.stdin, flush=True)
                assert browser.stdout.readline().strip() == "restart"
            with service(port):
                out, _ = browser.communicate("ready\n", timeout=60)
                assert browser.returncode == 0 and out.strip() == "passed"
        finally:
            if browser.poll() is None:
                browser.kill()

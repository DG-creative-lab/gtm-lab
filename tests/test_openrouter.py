"""No live provider calls. Exercise PKCE and its one-use, session-bound handles."""

import asyncio
import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import httpx2 as httpx
import pytest
from fastapi import HTTPException

from gtm_lab.adapters import openrouter, web_experiment


def test_exchange_and_expiry(monkeypatch):
    current = {}
    client = httpx.AsyncClient

    def respond(request):
        assert str(request.url) == "https://openrouter.ai/api/v1/auth/keys"
        body = json.loads(request.content)
        assert set(body) == {"code", "code_verifier", "code_challenge_method"}
        assert body["code"] == "test-code"
        assert body["code_challenge_method"] == "S256"
        proof = hashlib.sha256(body["code_verifier"].encode()).digest()
        assert base64.urlsafe_b64encode(proof).rstrip(b"=").decode() == current["challenge"]
        return httpx.Response(200, json={"key": "sk-or-v1-" + "f" * 64})

    def make_client(**kwargs):
        assert not kwargs["follow_redirects"]
        return client(**kwargs, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(httpx, "AsyncClient", make_client)

    async def exercise():
        connections = openrouter.Connections()
        start = connections.begin("alice", "https://review.example")
        url = urlsplit(start["url"])
        params = parse_qs(url.query)
        assert url.netloc == "openrouter.ai" and url.path == "/auth"
        assert "code_verifier" not in params and start["ticket"] not in start["url"]
        current["challenge"] = params["code_challenge"][0]
        args = (start["ticket"], params["state"][0], "test-code")
        with pytest.raises(HTTPException):
            await connections.complete("bob", *args)
        with pytest.raises(HTTPException):
            connections.key("alice", start["ticket"])
        result = await connections.complete("alice", *args)
        handle = result["handle"]
        assert connections.key("alice", handle) == "sk-or-v1-" + "f" * 64
        connections.entries[handle].expires = 0
        with pytest.raises(HTTPException):
            connections.key("alice", handle)

    asyncio.run(exercise())


def test_logout_during_exchange(monkeypatch):
    async def exercise():
        started = asyncio.Event()
        release = asyncio.Event()

        async def wait(code, verifier):
            started.set()
            await release.wait()
            return "sk-or-v1-" + "d" * 64

        monkeypatch.setattr(openrouter, "exchange", wait)
        connections = openrouter.Connections()
        start = connections.begin("alice", "https://review.example")
        state = parse_qs(urlsplit(start["url"]).query)["state"][0]
        args = ("alice", start["ticket"], state, "code")
        task = asyncio.create_task(connections.complete(*args))
        await asyncio.wait_for(started.wait(), 1)
        with pytest.raises(HTTPException):
            await connections.complete(*args)
        connections.forget("alice")
        release.set()
        with pytest.raises(HTTPException):
            await task
        assert not connections.entries

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("status", "metadata", "guidance"),
    [
        (403, {"limit_source": "openrouter_key_limit"}, "remaining spending limit"),
        (402, {"limit_source": "openrouter_key_limit"}, "remaining spending limit"),
        (403, {}, "Check your access"),
    ],
)
def test_web_search_uses_structured_budget_errors(monkeypatch, status, metadata, guidance):
    client = httpx.AsyncClient

    def respond(request):
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        return httpx.Response(
            status,
            json={"error": {"code": status, "message": "private-marker", "metadata": metadata}},
        )

    def make_client(**kwargs):
        return client(**kwargs, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(httpx, "AsyncClient", make_client)
    with pytest.raises(web_experiment.SearchFailure, match=guidance) as failure:
        asyncio.run(web_experiment.search("simulated-key", "What fits this shopper?"))
    assert "private-marker" not in str(failure.value)

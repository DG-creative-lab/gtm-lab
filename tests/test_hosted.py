"""Run with GTM_TEST_DATABASE_URL pointing at a disposable local PostgreSQL database."""

import asyncio
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

DSN = os.environ.get("GTM_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="Use make check-hosted with local PostgreSQL")
ORIGIN = "https://review.example"
COOKIE = "__Host-gtm_reviewer"
BASE = "/api/projects/grind"
URL = "/api/workspace"


@contextmanager
def reviewers():
    from psycopg.conninfo import conninfo_to_dict

    from gtm_lab.adapters.postgres import pool
    from gtm_lab.workspace import access

    info = conninfo_to_dict(DSN)
    assert info["dbname"].endswith("_test")
    assert info["host"].startswith("/") or info["host"] in {"127.0.0.1", "localhost"}
    with pool(DSN) as connections:
        access.migrate(connections)
        # The throttle is shared across the entire disposable database.
        with connections.connection() as db:
            db.execute("DELETE FROM gtm_access.failures")
        labels, codes = [], []
        try:
            for _ in range(2):
                label = uuid4().hex
                codes.append(access.manage(connections, "invite", label))
                labels.append(label)
            yield connections, labels, codes
        finally:
            try:
                for label in labels:
                    access.manage(connections, "revoke", label)
                    access.manage(connections, "purge", label)
            finally:
                with connections.connection() as db:
                    db.execute("DELETE FROM gtm_access.failures")


@pytest.fixture
def accounts():
    with reviewers() as value:
        yield value


def client():
    from gtm_lab.hosted import hosted_app

    return TestClient(
        hosted_app(ORIGIN, DSN), base_url=ORIGIN, headers={"origin": ORIGIN}, follow_redirects=False
    )


def login(c, code):
    result = c.post("/login", data={"password": code})
    assert result.status_code == 303
    for flag in ("HttpOnly", "Secure", "SameSite=strict"):
        assert flag in result.headers["set-cookie"]
    token = c.cookies[COOKIE]
    page = c.get("/")
    assert code not in page.text and token not in page.text
    c.headers["x-gtm-page"] = re.search('name="gtm-page" content="([0-9a-f]+)"', page.text)[1]
    return token


def logout(c, page=None):
    return c.post("/logout", data={"page": c.headers["x-gtm-page"] if page is None else page})


def test_reviewer_provider_access(accounts, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from gtm_lab.adapters import openrouter
    from gtm_lab.adapters.models import offline

    calls = []
    router_key = "sk-or-v1-" + "b" * 64
    direct_key = "sk-" + "a" * 32

    async def exchange(code, verifier):
        assert code == "one-time" and len(verifier) == 43
        return router_key

    def provider(route, *, key):
        calls.append((route, key))
        step = iter(["case_destination", None])
        return offline(lambda: next(step))

    monkeypatch.setattr(openrouter, "exchange", exchange)
    monkeypatch.setattr("gtm_lab.server.live", provider)
    base = "/api/openrouter/"
    with client() as c:
        assert c.post(base + "start", json={}).status_code == 401
        assert (
            c.get("/openrouter/callback/opaque?code=example").headers["referrer-policy"]
            == "no-referrer"
        )
        alice, bob = accounts[2]
        login(c, alice)
        assert c.post(base + "start", json={}, headers={"X-GTM-Page": "stale"}).status_code == 401
        assert (
            c.post(base + "start", json={}, headers={"Origin": "https://other.example"}).status_code
            == 403
        )
        start = c.post(base + "start", json={}).json()
        params = parse_qs(urlsplit(start["url"]).query)
        assert params["callback_url"][0].startswith(ORIGIN + "/openrouter/callback/")
        payload = {"ticket": start["ticket"], "state": params["state"][0], "code": "one-time"}
        assert c.post(base + "complete", json={**payload, "state": "wrong"}).status_code == 400
        complete = c.post(base + "complete", json=payload)
        assert router_key not in complete.text
        handle = complete.json()["handle"]
        assert c.post(base + "complete", json=payload).status_code == 410
        chat = c.post(BASE + "/chats", json={"title": "Guided"}).json()["id"]

        def ask(route, headers, mode="guided"):
            return c.post(
                BASE + "/chats/" + chat + "/" + str(uuid4()),
                headers=headers,
                json={"route": route, "text": "Which link?", "mode": mode},
            )

        direct = {"Authorization": "Bearer " + direct_key}
        connected = {"X-GTM-Connection": handle}
        assert c.get(URL, headers=direct).status_code == 403
        assert ask("openai", {}).status_code == 400
        assert ask("openai", {"Authorization": "Bearer " + router_key}).status_code == 400
        assert ask("openrouter", direct).status_code == 403
        assert ask("openai", connected).status_code == 403
        assert ask("openrouter", connected | direct).status_code == 403
        assert ask("openai", direct, "research").status_code == 403
        assert ask("openrouter", connected, "selection").status_code == 403
        assert ask("personal", {}).status_code == 403
        assert not calls
        for provider_id, headers in [("openai", direct), ("openrouter", connected)]:
            response = ask(provider_id, headers)
            assert response.status_code == 200
            assert "case_destination" in response.text
            for secret in (handle, router_key, direct_key):
                assert (
                    secret not in response.text
                    and secret not in c.get(URL, params={"thread": chat}).text
                )
        assert calls == [("openai", direct_key), ("openrouter", router_key)]
        # Another browser with the same invitation still has a different login.
        token, page = c.cookies[COOKIE], c.headers["x-gtm-page"]
        for reviewer in [alice, bob]:
            c.cookies.clear()
            login(c, reviewer)
            other = c.post(BASE + "/chats", json={"title": "Other"}).json()["id"]
            assert (
                c.post(
                    BASE + "/chats/" + other + "/" + str(uuid4()),
                    headers=connected,
                    json={"route": "openrouter", "text": "Test"},
                ).status_code
                == 410
            )
            assert logout(c).status_code == 303
        c.cookies.clear()
        c.cookies.set(COOKIE, token)
        c.headers["x-gtm-page"] = page
        assert c.post(base + "disconnect", json={"handle": handle}).status_code == 200
        assert ask("openrouter", connected).status_code == 410
        assert len(calls) == 2


def test_interrupted_paid_turn_requires_a_confirmed_new_operation(accounts, monkeypatch):
    from gtm_lab.adapters.models import offline
    from gtm_lab.adapters.postgres import PostgresStore

    original = str(uuid4())
    finish = PostgresStore.finish
    calls = []

    def fail_original(self, key, result):
        if key == original:
            assert result["requests"] == 5
            raise OSError("Simulated result save failure")
        finish(self, key, result)

    def provider(route, *, key):
        steps = iter(["case_destination"] * 4 + [None])

        def call():
            calls.append(route)
            return next(steps)

        return offline(call)

    monkeypatch.setattr(PostgresStore, "finish", fail_original)
    monkeypatch.setattr("gtm_lab.server.live", provider)
    with client() as c:
        login(c, accounts[2][0])
        chat = c.post(BASE + "/chats", json={"title": "Paid budget"}).json()["id"]
        path = f"{BASE}/chats/{chat}/"
        paid = {"route": "openai", "text": "Which link?", "mode": "guided"}
        auth = {"Authorization": "Bearer sk-" + "a" * 32}

        def ask(operation, **options):
            return c.post(path + operation, headers=auth, json=paid | options)

        assert "Unable to confirm completion" in ask(original).text
        assert len(calls) == 5
        fresh = str(uuid4())
        assert "confirm_new_paid" in ask(original, retry=True, confirm_new_paid=True).text
        assert "confirm_new_paid" in ask(fresh).text
        assert len(calls) == 5
        assert (
            "case_destination" in c.post(path + str(uuid4()), json=paid | {"route": "offline"}).text
        )
        assert "confirm_new_paid" in ask(fresh).text
        completed = ask(fresh, confirm_new_paid=True)
        assert "case_destination" in completed.text and len(calls) == 10
        assert json.loads(ask(fresh, retry=True).text)["result"]["requests"] == 5
        assert len(calls) == 10


@pytest.mark.parametrize("reject", [False, True])
def test_hosted_sdk_client_closes_on_its_worker_loop(accounts, monkeypatch, reject):
    import httpx
    import openai

    sdk = openai.AsyncOpenAI
    requested, closed = [], []

    async def respond(request):
        requested.append(asyncio.get_running_loop())
        if reject:
            return httpx.Response(403, json={"error": {"message": "Rejected"}})
        output = (
            [
                {
                    "id": "fc_1",
                    "type": "function_call",
                    "call_id": "call_1",
                    "name": "case_destination",
                    "arguments": "{}",
                    "status": "completed",
                }
            ]
            if len(requested) == 1
            else [
                {
                    "id": "msg_1",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": "Done", "annotations": []}],
                }
            ]
        )
        return httpx.Response(
            200,
            json={
                "id": "resp_1",
                "object": "response",
                "created_at": 1775000000,
                "status": "completed",
                "model": json.loads(request.content)["model"],
                "output": output,
                "tools": [],
                "tool_choice": "auto",
                "parallel_tool_calls": False,
            },
        )

    class Transport(httpx.MockTransport):
        async def aclose(self):
            closed.append(asyncio.get_running_loop())
            await super().aclose()

    def provider(**kwargs):
        return sdk(**kwargs, http_client=httpx.AsyncClient(transport=Transport(respond)))

    monkeypatch.setattr(openai, "AsyncOpenAI", provider)
    with client() as c:
        login(c, accounts[2][0])
        chat = c.post(BASE + "/chats", json={"title": "SDK lifecycle"}).json()["id"]
        response = c.post(
            f"{BASE}/chats/{chat}/{uuid4()}",
            headers={"Authorization": "Bearer sk-" + "a" * 32},
            json={"route": "openai", "text": "Which link?", "mode": "guided"},
        )
        result = json.loads(response.text.splitlines()[-1])["result"]
        assert result["status"] == ("incomplete" if reject else "complete")
        assert len(requested) == (1 if reject else 2)
        assert closed == [requested[0]]
        assert all(loop is closed[0] for loop in requested)


def test_restart_and_isolation(accounts):
    _, _, (alice, bob) = accounts
    with client() as c:
        assert c.get("/").status_code == 303
        assert c.get(URL).status_code == 401
        assert c.get("/dept.svg").status_code == 401
        assert (
            c.post(
                "/login", data={"password": alice}, headers={"origin": "https://other.example"}
            ).status_code
            == 403
        )
        assert c.post("/login", data={"password": "guess"}).status_code == 401
        token = login(c, alice)
        page = c.headers["x-gtm-page"]
        workspace = c.get(URL).json()
        assert workspace["hosted"] and workspace["pilot"] and not workspace["personal"]
        assert c.get(BASE + "/lead").json()["example"]
        assert c.get("/api/storefront-study").status_code == 404
        assert c.post(BASE + "/discovery", json={}).status_code == 403
        project = c.post(
            "/api/projects", json={"name": "Alice's project", "template": "grind"}
        ).json()["id"]
        chat = c.post(BASE + "/chats", json={"title": "Alice only"}).json()["id"]
        path = BASE + "/chats/" + chat + "/" + str(uuid4())
        question = {"text": "Compare shopper occasions and the first Grind blend"}
        assert c.post(path, json={**question, "route": "personal"}).status_code == 403
        answer = c.post(path, json=question)
        assert answer.status_code == 200 and "analyse_shopper_occasions" in answer.text
        original = c.get(URL, params={"thread": chat}).json()["history"]
        assert len(original) == 1 and original[0]["result"]["status"] == "complete"

    with client() as c:
        c.cookies.set(COOKIE, token, domain="review.example", path="/")
        assert c.get(URL).status_code == 401
        c.headers["x-gtm-page"] = page
        assert c.get(URL, params={"thread": chat}).json()["history"] == original
        assert (
            c.get(URL, params={"project": project}).json()["project"]["name"] == "Alice's project"
        )
        assert c.post(path, json=question).status_code == 200
        assert len(c.get(URL, params={"thread": chat}).json()["history"]) == 1
        login(c, bob)
        assert c.get(URL, headers={"x-gtm-page": page}).status_code == 401
        assert (
            c.post(
                BASE + "/chats", json={"title": "stale"}, headers={"x-gtm-page": page}
            ).status_code
            == 401
        )
        assert "Alice" not in c.get(URL).text
        assert c.get(URL, params={"project": project}).status_code == 404
        assert c.get(URL, params={"thread": chat}).status_code == 404
        assert c.post(path, json=question).status_code == 404
        for stale in (page, ""):
            rejected = logout(c, stale)
            assert rejected.status_code == 401 and "set-cookie" not in rejected.headers
            assert c.get(URL).status_code == 200
        assert logout(c).status_code == 303
        assert c.get(URL).status_code == 401
        login(c, alice)
        assert c.get(URL, params={"thread": chat}).json()["history"] == original


def test_access_lifecycle(accounts):
    from gtm_lab.workspace import access

    connections, (alias, _), (code, _) = accounts
    with pytest.raises(ValueError):
        access.manage(connections, "invite", alias)
    with pytest.raises(ValueError):
        access.manage(connections, "purge", alias)
    with client() as c:
        token = login(c, code)
        workspace = access.resolve(connections, token)
        signed_out = logout(c)
        assert signed_out.status_code == 303 and "set-cookie" not in signed_out.headers
        assert not access.resolve(connections, token)
        token = login(c, code)
        with connections.connection() as db:
            db.execute(
                "UPDATE gtm_access.sessions SET expires=now() WHERE workspace=%s", (workspace,)
            )
        assert c.get(URL).status_code == 401
        login(c, code)
        new = access.manage(connections, "rotate", alias)
        assert c.get(URL).status_code == 401
        assert c.post("/login", data={"password": code}).status_code == 401
        assert access.resolve(connections, login(c, new)) == workspace
        access.manage(connections, "revoke", alias)
        assert c.get(URL).status_code == 401
        assert c.post("/login", data={"password": new}).status_code == 401


def test_slow_chat_storage_does_not_block_health(accounts, monkeypatch):
    from gtm_lab.adapters.postgres import PostgresStore

    claim_turn = PostgresStore.claim_turn
    review_answer = PostgresStore.review_answer
    started, release, reviewing = Event(), Event(), Event()

    @contextmanager
    def slow_claim(self, *, retry=False):
        if not reviewing.is_set():
            started.set()
            assert release.wait(10)
        with claim_turn(self, retry=retry) as claimed:
            yield claimed

    def slow_review(self, *args):
        started.set()
        assert release.wait(10)
        return review_answer(self, *args)

    monkeypatch.setattr(PostgresStore, "claim_turn", slow_claim)
    monkeypatch.setattr(PostgresStore, "review_answer", slow_review)
    _, _, (code, _) = accounts
    with client() as c, ThreadPoolExecutor(max_workers=2) as executor:

        def check_health_while_pending(pending):
            try:
                assert started.wait(5)
                health = executor.submit(c.get, "/login").result(timeout=3)
                assert health.status_code == 200 and not pending.done()
            finally:
                release.set()
            return pending.result(timeout=5)

        login(c, code)
        chat = c.post(BASE + "/chats", json={"title": "Slow claim"}).json()["id"]
        operation = uuid4()
        answer = executor.submit(
            c.post,
            f"{BASE}/chats/{chat}/{operation}",
            json={"text": "Compare shopper occasions and the first Grind blend"},
        )
        assert "analyse_shopper_occasions" in check_health_while_pending(answer).text
        assert c.get(URL, params={"thread": chat}).json()["history"][0]["result"]["status"] == (
            "complete"
        )
        started.clear()
        release.clear()
        reviewing.set()
        review = executor.submit(
            c.post,
            f"{BASE}/chats/{chat}/reviews/{operation}",
            json={"verdict": "ready", "expected_seq": 0},
        )
        assert check_health_while_pending(review).json()["verdict"] == "ready"


def test_answer_feedback_cannot_change_recall_during_chat_on_another_app(accounts, monkeypatch):
    from gtm_lab.adapters.postgres import PostgresStore

    _, _, (code, _) = accounts
    active = str(uuid4())
    history = PostgresStore.history
    recalled, release = Event(), Event()

    def hold_after_recall(self, limit=30, *, before=None):
        entries = history(self, limit, before=before)
        if before == active:
            recalled.set()
            assert release.wait(10)
        return entries

    monkeypatch.setattr(PostgresStore, "history", hold_after_recall)
    with client() as c, client() as peer, ThreadPoolExecutor(max_workers=1) as executor:
        token = login(c, code)
        peer.cookies.set(COOKIE, token, domain="review.example", path="/")
        peer.headers["x-gtm-page"] = c.headers["x-gtm-page"]
        chat = c.post(BASE + "/chats", json={"title": "Shared turn guard"}).json()["id"]
        path = f"{BASE}/chats/{chat}"
        previous = uuid4()
        question = {"text": "Compare shopper occasions and the first Grind blend"}
        assert "analyse_shopper_occasions" in c.post(f"{path}/{previous}", json=question).text
        review = f"{path}/reviews/{previous}"
        feedback = {"verdict": "revise", "expected_seq": 0}
        answer = executor.submit(c.post, f"{path}/{active}", json=question)
        try:
            assert recalled.wait(5)
            assert peer.post(review, json=feedback).status_code == 409
        finally:
            release.set()
        assert "analyse_shopper_occasions" in answer.result(timeout=5).text
        assert peer.post(review, json=feedback).json()["verdict"] == "revise"


@pytest.mark.parametrize("action", ["rotate", "revoke"])
def test_expiry_cleanup_does_not_deadlock_code_changes(accounts, action):
    from gtm_lab.workspace import access

    connections, (alias, _), (code, _) = accounts
    _, expired = access.enter(connections, code, "")
    with connections.connection() as db:
        db.execute(
            "UPDATE gtm_access.sessions SET expires=now() WHERE token_hash=%s",
            (access.digest(expired),),
        )
    cleaned, locked = Event(), Event()

    def observed_pool(after):
        @contextmanager
        def connection():
            with connections.connection() as db:

                def execute(query, *args):
                    result = db.execute(query, *args)
                    after(query)
                    return result

                yield SimpleNamespace(execute=execute, transaction=db.transaction)

        return SimpleNamespace(connection=connection)

    def after_cleanup(query):
        if query == "DELETE FROM gtm_access.sessions WHERE expires <= now()":
            cleaned.set()
            assert locked.wait(5)

    def after_reviewer_lock(query):
        if "FOR UPDATE" in query:
            locked.set()

    with ThreadPoolExecutor(max_workers=2) as executor:
        login_attempt = executor.submit(access.enter, observed_pool(after_cleanup), code, expired)
        assert cleaned.wait(5)
        change = executor.submit(access.manage, observed_pool(after_reviewer_lock), action, alias)
        new_code = change.result(timeout=8)
        assert login_attempt.result(timeout=8) == (401, None)
    assert access.resolve(connections, expired) is None
    if action == "rotate":
        assert access.enter(connections, new_code, "")[0] == 303


def test_transactions_guards_and_research_resume(accounts):
    from gtm_lab.adapters.postgres import PostgresStore
    from gtm_lab.adapters.relational import Conflict
    from gtm_lab.workspace.access import enter, resolve
    from gtm_lab.workspace.projects import NewProject

    connections, _, codes = accounts
    owners = [resolve(connections, enter(connections, x, "")[1]) for x in codes]
    a, b = [PostgresStore(connections, owner) for owner in owners]
    peer = PostgresStore(connections, owners[0])
    with a.claim_turn(), b.claim_turn(), pytest.raises(Conflict), peer.claim_turn():
        pass
    with peer.claim_turn():
        pass
    a.save_discovery("v", None, "stamp", "{}")
    with pytest.raises(Conflict):
        peer.save_discovery("v", None, "new", "{}")
    a.save_merchant("v", None, "one", {"products": []})
    with pytest.raises(Conflict):
        peer.save_merchant("v", "stale", "two", {})
    assert b.merchant_snapshot("v") is None
    with a.decision_writer() as append:
        assert a.captures() == []
        append("v", {"approved": True})
    assert peer.decision_history("v") == [{"approved": True}]
    assert not b.decision_history("v")
    assert a.add({"slot": "1"}, catalogue_guard=("v", "stamp"))
    assert b.add({"slot": "1", "other": True})
    assert a.captures() == [{"slot": "1"}]
    child = a.scoped(a.create_project(NewProject(name="p", template="grind"), "{}"))
    child.add({"slot": "1", "child": True})
    assert child.captures() == [{"slot": "1", "child": True}]
    assert a.captures() == [{"slot": "1"}]
    result = {
        "status": "complete",
        "evaluation": {"output": {"state": "ready", "lessons": []}, "workflow": {"a": True}},
    }
    for key, mode, parent in [
        ("a", "objectives", None),
        ("b", "programme", "a"),
        ("c", "resume", "b"),
    ]:
        request = {
            "mode": mode,
            "question": {"text": "q"},
            "scope": {"parent": parent},
            "version": "v",
        }
        a.start(key, request)
        a.finish(key, result)
    assert peer.research_head()["id"] == "c" and not peer.research_head()["blocked"]
    assert a.recent_research() == "archive"
    assert len(a.history(-1)) == 3
    assert a.history(1, before="c")[0]["id"] == "b"
    assert a.chats()[0]["version"] == "v"
    assert a.overview_checks()["workflow"] == 3
    assert a.review_answer("a", "revise", None, 0)["seq"] == 1
    assert peer.research_head()["blocked"]
    assert not b.research_head() and b.history() == []
    with pytest.raises(Conflict):
        peer.review_answer("a", "ready", None, 0)


def test_neon_endpoint_validation():
    from psycopg.conninfo import conninfo_to_dict

    from gtm_lab.adapters.postgres import pool

    with pytest.raises(ValueError):
        pool("")
    with pytest.raises(ValueError):
        pool("postgresql://invalid.example/gtm?sslmode=disable")
    connections = pool("postgresql://example.invalid/gtm?sslmode=require&channel_binding=require")
    params = conninfo_to_dict(connections.conninfo)
    assert params["sslmode"] == "verify-full" and params["sslrootcert"] == "system"
    assert params["channel_binding"] == "require"


def test_concurrent_catalogue_changes_have_one_winner(accounts):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from gtm_lab.adapters.postgres import PostgresStore
    from gtm_lab.adapters.relational import Conflict
    from gtm_lab.workspace.access import enter, resolve

    connections, _, codes = accounts
    owner = resolve(connections, enter(connections, codes[0], "")[1])
    ready = Barrier(2, timeout=10)

    def write(stamp):
        store = PostgresStore(connections, owner)
        ready.wait()
        try:
            store.save_discovery("race", None, stamp, stamp)
            return stamp
        except Conflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        winners = [v for v in executor.map(write, ["first", "second"]) if v]
    assert winners == [PostgresStore(connections, owner).discovery_snapshot("race")]


def test_reviewer_web_evidence_is_separate_and_persistent(accounts, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    async def exchange(code, verifier):
        return "sk-or-v1-" + "c" * 64

    async def search(key, prompt):
        assert key == "sk-or-v1-" + "c" * 64
        return {
            "text": "Sample only.",
            "sources": ["https://example.org/offer"],
            "model": "demo",
            "engine": "Exa",
        }

    monkeypatch.setattr("gtm_lab.adapters.openrouter.exchange", exchange)
    monkeypatch.setattr("gtm_lab.adapters.web_experiment.search", search)
    alice, bob = accounts[2]
    with client() as c:
        login(c, alice)
        intake = {
            "documents": [
                {
                    "title": "Product guide",
                    "text": "Product: Chalk\nMarket: UK\nInternal: only-alice-582",
                }
            ],
            "text": "Brand: Delta\nGoal: Check visibility\nBehaviour: Indoor use\nAudience: Climbers\nPlatforms: ChatGPT Search\nQuestion: What chalk is good for indoor bouldering in the UK?",
        }
        spec = {
            "name": "Indoor",
            "intake": intake,
            "scope": c.post("/api/planning/clarify", json=intake).json()["values"],
        }
        revision = c.post("/api/planning/preview", json=spec).json()["revision"]
        pid = c.post(
            "/api/planning/approve", json={**spec, "revision": revision, "approved": True}
        ).json()["id"]
        url = URL + "?project=" + pid
        workspace = c.get(url).json()
        slot, row = next(iter(workspace["plan"].items()))
        params = {"slot": slot, "revision": workspace["revision"], "prompt": row["prompt"]}
        path = f"/api/projects/{pid}/evidence"
        start = c.post("/api/openrouter/start", json={}).json()
        state = parse_qs(urlsplit(start["url"]).query)["state"][0]
        handle = c.post(
            "/api/openrouter/complete",
            json={"ticket": start["ticket"], "state": state, "code": "once"},
        ).json()["handle"]
        headers = {"X-GTM-Connection": handle}
        trial = c.post(
            path, json={**params, "action": "search", "approved": True}, headers=headers
        ).json()
        assert trial["status"] == "review"
        assert (
            c.post(path, json={**params, "action": "reject", "run": trial["id"]}).json()["status"]
            == "rejected"
        )
        answer = {
            "slot": slot,
            "prompt": row["prompt"],
            "text": "Demo capture",
            "observed_at": "2025-06-01T00:00:00Z",
            "setup": "UK",
            "review": {"label": "absent", "note": "No brand."},
        }
        assert (
            c.post(
                "/api/review?project=" + pid, json=answer | {"text": "a@example.org"}
            ).status_code
            == 422
        )
        assert c.post("/api/review?project=" + pid, json=answer).status_code == 200
    with client() as c:
        login(c, alice)
        stored = c.get(url).json()
        assert (
            stored["experiments"][0]["status"] == "rejected" and stored["coverage"]["reviewed"] == 1
        )
        assert handle not in str(stored)
        assert "only-alice-582" in str(stored["campaign"]["documents"])
        logout(c)
        login(c, bob)
        assert c.get(url).status_code == 404
        assert not c.get(URL).json()["experiments"]
        assert "only-alice-582" not in c.get(URL).text


def test_library_migration_and_workspace_isolation(accounts):
    from psycopg import sql

    from gtm_lab.adapters.postgres import schema
    from gtm_lab.workspace import access

    connections, (label, _), (alice, bob) = accounts
    with connections.connection() as db:
        workspace = db.execute(
            "SELECT workspace FROM gtm_access.reviewers WHERE label=%s", (label,)
        ).fetchone()[0]
        # Recreate the pre-library schema in this disposable test account.
        db.execute(sql.SQL("DROP TABLE {}.brand_versions").format(schema(workspace)))
        db.execute("DELETE FROM gtm_access.migrations WHERE version>=2")
    access.migrate(connections)
    path = "/api/knowledge"
    data = {
        "brand": "Field",
        "market": "Ireland",
        "profile": "Birding",
        "policies": "Alice only",
        "products": [{"sku": "A2", "item": "Binoculars", "facts": "8x"}],
    }
    with client() as c:
        assert c.get(path).status_code == 401
        login(c, alice)
        first = c.post(path, json={"action": "create", "data": data, "approved": True}).json()
        assert first["version"] == 1
        logout(c)
        login(c, bob)
        assert c.get(path).json() == []
        assert (
            c.post(
                path, json={"action": "archive", "approved": True, "expected": 1, "id": first["id"]}
            ).status_code
            == 409
        )
        response = c.post(
            "/api/planning/clarify",
            json={"text": "Which products?", "selection": dict(first, sku="A2")},
        )
        assert response.status_code == 409 and "Alice only" not in response.text
    access.migrate(connections)
    with client() as c:
        login(c, alice)
        assert c.get(path).json()[0]["data"]["policies"] == "Alice only"


def test_hosted_analyst_reused_sku_in_distinct_workspaces(accounts):
    from evaluations.knowledge_trial import BAG, LAMP

    _, _, codes = accounts
    private = []
    with client() as c:
        for code, brand, excluded in zip(
            codes, (LAMP, BAG), ("Briarwake", "Rillforge"), strict=True
        ):
            login(c, code)
            ref = c.post(
                "/api/knowledge", json={"action": "create", "approved": True, "data": brand}
            ).json()
            intake = {
                "selection": dict(ref, sku="C-17"),
                "text": "Goal: Review terms\nAudience: Online shoppers\nBehaviour: Compare products\nPlatforms: Meta Muse",
            }
            scope = c.post("/api/planning/clarify", json=intake).json()["values"]
            proposal = {"name": "Terms", "intake": intake, "scope": scope}
            revision = c.post("/api/planning/preview", json=proposal).json()["revision"]
            project = c.post(
                "/api/planning/approve", json=dict(proposal, revision=revision, approved=True)
            ).json()["id"]
            chats = f"/api/projects/{project}/chats"
            thread = c.post(chats, json={"title": "Check terms"}).json()["id"]
            path = f"{chats}/{thread}/{uuid4()}"
            response = c.post(
                path, json={"text": "Show the commercial policy for the selected product."}
            )
            assert response.status_code == 200 and "check_sources" in response.text
            saved = c.get(URL, params={"thread": thread, "project": project}).json()["history"]
            answer = saved[0]["result"]["report"]["answer"]
            assert brand["policies"] in answer and brand["brand"] in answer and "C-17" in answer
            assert excluded not in json.dumps(saved)
            if private:
                assert c.get(URL, params=private[0]).status_code == 404
            private.append({"project": project, "thread": thread})
            logout(c)
        login(c, codes[0])
        assert c.get(URL, params=private[1]).status_code == 404


def test_workspace_procedures_across_reviewer_schemas(accounts):
    from psycopg import sql

    from evaluations.knowledge_trial import LAMP
    from gtm_lab.adapters.postgres import schema
    from gtm_lab.workspace import access

    connections, (label, _), (alice, bob) = accounts
    with connections.connection() as db:
        workspace = db.execute(
            "SELECT workspace FROM gtm_access.reviewers WHERE label=%s", (label,)
        ).fetchone()[0]
        db.execute(sql.SQL("DROP TABLE {}.procedure_versions").format(schema(workspace)))
        db.execute("DELETE FROM gtm_access.migrations WHERE version=3")
    access.migrate(connections)
    base = "/api/knowledge/procedures/"
    with client() as c:
        login(c, alice)
        ref = c.post(
            "/api/knowledge", json={"action": "create", "approved": True, "data": LAMP}
        ).json()
        path = base + ref["id"] + "/1"
        edit = {
            "brand": ref["id"],
            "version": 1,
            "task": "identity",
            "expected": 0,
            "draft": {
                "title": "Private handoff",
                "trigger": "Different barcodes",
                "task": "identity",
                "steps": ["Ask Cedar desk"],
                "stop": "Wait for reply",
                "exception": "Other sizes",
            },
        }
        preview = c.post(base + "preview", json=edit)
        assert preview.status_code == 200
        approve = preview.json() | {"approved": True}
        assert c.get(path).json() == []
        assert c.post(base + "approve", json=approve).status_code == 200
        logout(c)
        login(c, bob)
        assert c.get(path).status_code == 409
        assert c.post(base + "approve", json=approve).status_code == 409
        assert c.post(base + "preview", json=edit).status_code == 409
        logout(c)
        login(c, alice)
        assert "Cedar desk" in c.get(path).text
        assert c.post(base + "approve", json=approve).json()["revision"] == 1
        assert len(c.get(path).json()) == 1

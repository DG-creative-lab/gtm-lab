"""Run with GTM_TEST_DATABASE_URL pointing at a disposable local PostgreSQL database."""

import os
import re
from contextlib import contextmanager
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
        labels = [uuid4().hex, uuid4().hex]
        codes = [access.manage(connections, "invite", label) for label in labels]
        try:
            yield connections, labels, codes
        finally:
            for label in labels:
                access.manage(connections, "revoke", label)
                access.manage(connections, "purge", label)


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
        assert c.post("/logout").status_code == 303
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
        assert c.post("/logout").status_code == 303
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

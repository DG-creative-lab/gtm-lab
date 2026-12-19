"""Pilot boundaries through the same mounted routes a visitor uses."""

import json
import secrets
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from gtm_lab.pilot import TTL, pilot_app

ORIGIN = "https://pilot.example"
SECRET = secrets.token_urlsafe(30)
URL = "/api/workspace"


@pytest.fixture
def visitor(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Visitor reached an owner or network adapter")

    for name in ("personal_key", "live", "sample"):
        monkeypatch.setattr(f"gtm_lab.server.{name}", forbidden)
    now = [5]
    app = pilot_app(ORIGIN, SECRET, clock=lambda: now[0])
    with TestClient(
        app, base_url=ORIGIN, headers={"origin": ORIGIN}, follow_redirects=False
    ) as browser:
        yield browser, now


def login(c):
    r = c.post("/login", data={"password": SECRET})
    assert r.status_code == 303
    header = r.headers["set-cookie"]
    assert "Secure" in header and "HttpOnly" in header and "SameSite=strict" in header
    assert SECRET not in header
    return c.cookies["__Host-gtm_visit"]


@pytest.mark.parametrize(
    "origin,password",
    [
        ("http://example.com", SECRET),
        ("https://example.com/sub", SECRET),
        ("https://*.example", SECRET),
        (ORIGIN, ""),
        (ORIGIN, "guess"),
    ],
)
def test_no_open_fallback(origin, password):
    with pytest.raises(ValueError):
        pilot_app(origin, password)


def test_sign_in_origin_throttle_expiry_and_logout(visitor):
    c, now = visitor
    assert c.get("/").headers["location"] == "/login"
    assert c.get("/login").headers["cache-control"] == "no-store"
    for path in (
        URL,
        "/api/projects/grind/lead",
        "/dept.svg",
        "/terra-feedback.json",
        "/index.html",
    ):
        assert c.get(path).status_code == 401
    assert c.post("/api/projects", json={}).status_code == 401
    assert c.get("/", headers={"host": "other.example"}).status_code == 400
    assert (
        c.post(
            "/login", headers={"origin": "https://other.example"}, data={"password": SECRET}
        ).status_code
        == 403
    )
    for _ in range(10):
        assert c.post("/login", data={"password": "wrong"}).status_code == 401
    assert c.post("/login", data={"password": SECRET}).status_code == 429
    now[0] += 61
    token = login(c)
    assert c.get(URL).json()["pilot"]
    assert c.get("/terra-feedback.json").status_code == 404
    assert c.get("/api/storefront-study").status_code == 404
    assert c.post("/logout", headers={"origin": "null"}).status_code == 403
    assert c.post("/logout").status_code == 303
    assert c.get(URL, headers={"cookie": "__Host-gtm_visit=" + token}).status_code == 401
    login(c)
    now[0] += TTL
    assert c.get(URL).status_code == 401


def test_pilot_isolation_offline_agent_and_session_rotation(visitor):
    c, _ = visitor
    token = login(c)
    data = c.get(URL).json()
    assert not data["personal"] and data["entries"] == []
    path = "/api/projects/grind"
    assert c.get(path + "/lead").json()["example"]
    assert (
        c.post(
            path + "/chats", json={"title": "A"}, headers={"origin": "https://other.example"}
        ).status_code
        == 403
    )
    chat = c.post(path + "/chats", json={"title": "Visitor only"}).json()["id"]

    def ask(**args):
        return c.post(
            path + "/chats/" + chat + "/" + str(uuid4()),
            json={"text": "Compare shopper occasions and the first Grind blend", **args},
        )

    for route in ("openai", "personal", "openrouter"):
        assert ask(route=route).status_code == 403
    for mode in ("research", "selection", "programme", "autonomous"):
        assert ask(mode=mode).status_code == 403
    for endpoint in ("merchant", "discovery", "variant-probe", "responses/google"):
        assert c.post(path + "/" + endpoint, json={}).status_code == 403
    assert c.get(URL, headers={"authorization": "Bearer test"}).status_code == 403
    assert c.post("/api/openrouter/start", json={}).status_code == 403
    assert c.get("/openrouter/callback/opaque").status_code == 404
    r = ask()
    assert r.status_code == 200
    result = json.loads(r.text.splitlines()[-1])["result"]
    assert [e["tool"] for e in result["events"]] == ["analyse_shopper_occasions"]
    assert [s["id"] for s in result["skills"]] == ["shopper_occasions"]
    assert "4/4 pairs" in result["report"]["answer"]
    assert c.get(URL + "?thread=" + chat).json()["history"]
    c.cookies.clear()
    second = login(c)
    assert second != token and c.get(URL + "?thread=" + chat).status_code == 404
    assert "Visitor only" not in c.get(URL).text
    assert ask().status_code == 404
    assert (
        c.get(URL + "?thread=" + chat, headers={"cookie": "__Host-gtm_visit=" + token}).status_code
        == 200
    )
    login(c)
    assert c.get(URL, headers={"cookie": "__Host-gtm_visit=" + second}).status_code == 401

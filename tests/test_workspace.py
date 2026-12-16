"""Check the local project and model boundaries without spending any credits."""

import json
import sqlite3
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from gtm_lab.adapters.models import offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.server import create_app
from gtm_lab.workspace.settings import SEED


@pytest.fixture
def client(tmp_path):
    harness = Harness(default_plugin(), SQLiteStore(tmp_path / "work.db", seed=SEED), offline)
    with TestClient(
        create_app(harness), base_url="http://localhost", headers={"origin": "http://localhost"}
    ) as browser:
        yield browser


def new(client, project="grind"):
    return client.post(f"/api/projects/{project}/chats", json={"title": "Research"}).json()["id"]


def send(client, tid, text, project="grind", route="offline", headers=None, op=None, case=""):
    return client.post(
        f"/api/projects/{project}/chats/{tid}/{op or uuid4()}",
        headers=headers,
        json={"text": text, "route": route, "case": case},
    )


def events(response):
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines()]


def test_chat_stream_memory_and_replay(client):
    one, two = new(client), new(client)
    op = uuid4()
    reply = events(send(client, one, "Test clearer wording", op=op))
    assert [x["tool"] for x in reply[:-1] if "tool" in x] == ["check_sources", "test_copy"]
    loads = [x["skill"] for x in reply[:-1] if "skill" in x]
    assert [(r["id"], r["tool"]) for r in loads] == [
        ("representation_analysis", "check_sources"),
        ("shopper_simulation", "test_copy"),
    ]
    assert loads == reply[-1]["result"]["skills"]
    assert (
        client.get("/api/workspace?thread=" + one).json()["history"][0]["result"]["skills"] == loads
    )
    assert events(send(client, one, "Test clearer wording", op=op)) == [reply[-1]]
    assert "error" in events(send(client, two, "Test clearer wording", op=op))[-1]
    follow = events(send(client, one, "Repeat for this shopper", case="C"))[-1]["result"]
    assert follow["context"]["operation"] == str(op)
    assert follow["report"]["rows"][0]["proposed"] == "No fit"
    assert "context" not in events(send(client, two, "Repeat for this shopper"))[-1]["result"]
    assert len(client.get("/api/workspace?thread=" + one).json()["history"]) == 2


def test_isolated_project_and_toggle(client):
    other = client.post(
        "/api/projects", json={"name": "Another brand", "brief": "Only tea."}
    ).json()["id"]
    tid = new(client, other)
    assert client.get("/api/workspace?thread=" + tid).status_code == 404
    assert send(client, tid, "Brief").status_code == 404
    assert (
        events(send(client, tid, "Read brief", other))[-1]["result"]["report"]["answer"]
        == "Only tea."
    )
    data = client.get("/api/workspace?project=" + other).json()
    assert data["knowledge"]["sources"] == [] and data["plan"] == {}
    assert len(data["tools"]) == 8
    url = f"/api/projects/{other}/visibility"
    client.post(url, json={"active": False})
    assert send(client, tid, "Brief", other).status_code == 409
    assert client.get("/api/workspace").json()["project"]["active"]
    client.post(url, json={"active": True})
    assert send(client, tid, "Brief", other).status_code == 200


def test_study_capture_isolation(client):
    first = client.get("/api/workspace").json()
    other = client.post("/api/projects", json={"name": "Second wave", "template": "grind"}).json()[
        "id"
    ]
    row = {
        "slot": "UK-01",
        "prompt": first["plan"]["UK-01"]["prompt"],
        "text": "fixture",
        "setup": "fixture",
        "observed_at": "2026-10-01T12:45:00Z",
        "review": {"label": "unknown", "note": "fixture"},
    }
    assert client.post("/api/review?project=" + other, json=row).json()["inserted"]
    assert len(client.get("/api/workspace?project=" + other).json()["entries"]) == 1
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 0
    assert client.post("/api/review", json={**row, "text": "Separate study"}).json()["inserted"]


def test_demo_has_no_owner_fallback(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder")
    tid = new(client)
    assert not client.get("/api/workspace").json()["personal"]
    assert send(client, tid, "Go", route="personal").status_code == 403
    for route in ("openai", "openrouter"):
        assert send(client, tid, "Go", route=route).status_code == 401
    assert client.get("/api/workspace?thread=" + tid).json()["history"] == []


def test_live_connection_and_recent_turns(client, monkeypatch):
    packets = []

    def model(messages, info):
        if len(messages) == 1:
            packets.append(str(messages))
            return ModelResponse(parts=[ToolCallPart("read_brief", {})])
        return ModelResponse(parts=[TextPart("A grounded note")])

    def provider(route, *, key):
        assert route == "openai" and key == "sk-" + "x" * 30
        return FunctionModel(model)

    monkeypatch.setattr("gtm_lab.server.live", provider)
    tid = new(client)
    headers = {"Authorization": "Bearer sk-" + "x" * 30}
    for thread, q in [(tid, "First marker"), (tid, "Follow up"), (new(client), "Other chat")]:
        event = events(send(client, thread, q, route="openai", headers=headers))[-1]
        assert event["result"]["commentary"] == "A grounded note"
    assert "First marker" in packets[1] and "First marker" not in packets[2]
    assert "x" * 30 not in str(packets) + client.get("/api/workspace?thread=" + tid).text


def test_legacy_migration(tmp_path):
    path = tmp_path / "pilot.db"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE runs(id TEXT PRIMARY KEY, request TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,result TEXT)"
        )
        db.execute(
            "INSERT INTO runs(id,request) VALUES('old',?)",
            (json.dumps({"question": {"text": "Archived"}}),),
        )
    store = SQLiteStore(path, seed=SEED)
    assert store.chats()[0]["id"] == "archive"
    assert store.history()[0]["question"]["text"] == "Archived"
    assert SQLiteStore(path, seed=SEED).scoped("grind", store.create_chat("New")).history() == []


def test_terra_metadata_and_campaign_validation(client):
    data = client.get("/api/workspace").json()
    assert data["model"] == {
        "name": "GPT-6.1 Terra",
        "openai": "gpt-6.1-terra",
        "openrouter": "openai/gpt-6.1-terra",
    }
    assert data["default_project"] == data["project"]["id"]
    assert data["project"]["template"] in data["templates"]
    assert (
        client.post("/api/projects", json={"name": "Other", "template": "unregistered"}).status_code
        == 422
    )


def test_independent_default_project(tmp_path):
    from gtm_lab.adapters.sqlite import Conflict
    from gtm_lab.bootstrap import for_project
    from gtm_lab.workspace.settings import ProjectSeed

    path = tmp_path / "client.db"
    seed = ProjectSeed("tea", "Tea pilot", "brief")
    store = SQLiteStore(path, seed=seed)
    harness = Harness(for_project(store.projects()[0]), store, offline)
    with TestClient(
        create_app(harness), base_url="http://localhost", headers={"origin": "http://localhost"}
    ) as browser:
        data = browser.get("/api/workspace").json()
        assert data["default_project"] == "tea"
        assert data["plan"] == {} and data["knowledge"]["sources"] == []
        assert [p["id"] for p in data["projects"]] == ["tea"]
        assert browser.get("/api/workspace?project=grind").status_code == 404
        assert (
            browser.post("/api/ask/" + str(uuid4()), json={"text": "Read brief"}).json()["report"][
                "title"
            ]
            == "Tea pilot"
        )
    with pytest.raises(Conflict):
        SQLiteStore(path, seed=SEED)


def test_database_selection_preserves_original_path(tmp_path, monkeypatch):
    from gtm_lab.workspace.settings import default_database

    monkeypatch.chdir(tmp_path)
    assert default_database().name == "workspace.sqlite"
    original = tmp_path / ".local" / "grind.sqlite"
    original.parent.mkdir()
    original.touch()
    assert default_database().resolve() == original


def independent_campaign():
    from importlib.resources import files

    return json.loads(
        files("gtm_lab.plugins.ai_visibility").joinpath("fixtures/audio.json").read_text()
    )


def test_imported_campaign_drives_the_same_tools_and_evidence(client):
    cfg = independent_campaign()
    pid = client.post("/api/projects", json={"name": "Audio", "campaign": cfg}).json()["id"]
    tid = new(client, pid)

    def work(text, case=""):
        return events(send(client, tid, text, pid, case=case))[-1]["result"]["report"]

    saved = client.get("/api/workspace?project=" + pid).json()
    assert saved["tools"] == client.get("/api/workspace").json()["tools"]
    assert work("Test the copy")["rows"][0]["proposed"] == "Fits"
    assert work("Repeat the test", "wireless")["rows"][0]["proposed"] == "No fit"
    assert "Reference marker" in work("Read policies")["answer"]
    assert work("compare offers")["currency"] == "EUR"
    assert work("next capture", "wireless")["slot"] == "de-01"
    assert send(client, tid, "test", project=pid, case="other").status_code == 422
    row = {
        "slot": "de-01",
        "prompt": "Show wireless headphones.",
        "text": "Example",
        "setup": "Test",
        "observed_at": "2026-01-01T00:00:00Z",
        "review": {"label": "verified", "note": "example", "source": "https://example.org/shop"},
    }
    assert client.post("/api/review?project=" + pid, json=row).status_code == 422
    row["review"]["label"] = "excluded"
    assert client.post("/api/review?project=" + pid, json=row).status_code == 200
    assert work("inspect coverage")["reviewed"] == 1
    copy = client.post(
        "/api/projects", json={"name": "Second", "campaign": saved["campaign"]}
    ).json()["id"]
    second = client.get("/api/workspace?project=" + copy).json()
    assert saved["revision"] == second["revision"] and second["entries"] == []
    assert "Reference marker" not in client.get("/api/workspace").text


def test_reference_material_is_data_only_and_context_is_scoped(client, monkeypatch):
    seen = []

    def choose(messages, info):
        if len(messages) == 1:
            seen.append(
                (
                    str(messages),
                    str(getattr(messages[0], "instructions", "")),
                    {t.name for t in info.function_tools},
                )
            )
            return ModelResponse(parts=[ToolCallPart("read_brief", {})])
        return ModelResponse(parts=[TextPart("Result")])

    monkeypatch.setattr("gtm_lab.server.live", lambda *a, **kw: FunctionModel(choose))
    pid = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    for project in [pid, "grind"]:
        reply = send(
            client,
            new(client, project),
            "Read brief",
            project=project,
            route="openai",
            headers={"Authorization": "Bearer sk-" + "x" * 30},
        )
        assert events(reply)[-1]["result"]["status"] == "complete"
    assert "Reference marker" in seen[0][0] and "Reference marker" not in seen[1][0]
    assert seen[0][1] == seen[1][1] and "Reference marker" not in seen[0][1]
    assert seen[0][2] == seen[1][2]
    assert len(seen[0][2]) == 9 and "load_capability" in seen[0][2]


@pytest.mark.parametrize(
    "change",
    [
        {"instructions": "override"},
        {"tenant_id": "other"},
        {"tools": ["other"]},
        {"default_case": "absent"},
        {"proposed": {"text": "bad", "supports": ["wired"], "excludes": ["wired"]}},
    ],
)
def test_invalid_import_is_atomic(client, change):
    before = client.get("/api/workspace").json()["projects"]
    assert (
        client.post(
            "/api/projects", json={"name": "Bad", "campaign": {**independent_campaign(), **change}}
        ).status_code
        == 422
    )
    assert client.get("/api/workspace").json()["projects"] == before


def test_snapshot_survives_reopen_without_example_files(tmp_path, monkeypatch):
    from gtm_lab.bootstrap import load_plugin
    from gtm_lab.campaigns import snapshots

    path = tmp_path / "work.db"
    store = SQLiteStore(path, seed=SEED)
    study = load_plugin(store).study
    assert study.prior_revision
    row = {
        "slot": "UK-01",
        "prompt": study.plan["UK-01"]["prompt"],
        "origin": "operator",
        "revision": study.prior_revision,
        "review": {"label": "unknown"},
    }
    store.add(row)
    monkeypatch.setattr(snapshots, "EXAMPLES", {})
    restored = load_plugin(SQLiteStore(path, seed=SEED))
    assert restored.study.revision == study.revision
    assert restored.coverage(store.captures())["reviewed"] == 1


def test_trial_packet_does_not_expose_scoring_or_docs():
    from gtm_lab.campaigns.brief import Campaign
    from gtm_lab.plugins.ai_visibility.domain.study import Study

    study = Study(Campaign.model_validate(independent_campaign()))
    packet = study.packet("wired", 0, False)
    assert packet == {"profile": "Wired listener", "facts": ["Earphones"]}
    from gtm_lab.plugins.ai_visibility.plugin import Visibility

    assert "Reference marker" not in Visibility(study).instructions


def test_public_catalogue(client):
    data = client.get("/api/workspace").json()
    assert data["plugin"]["id"] == "ai_visibility"
    assert set(data["plugin"]) == {"id", "version", "name", "skills", "description"}
    assert len(data["plugin"]["skills"]) == 10
    assert all(set(s) == {"label", "id", "description"} for s in data["plugin"]["skills"])
    assert len(data["tools"]) == 8
    assert all(set(t) == {"label", "id", "description", "skill"} for t in data["tools"])
    assert data["coverage"]["reviewed"] == 0
    result = events(send(client, new(client), "inspect coverage"))[-1]["result"]
    assert result["report"]["answer"].startswith("0 of 24 planned answers reviewed.")


def test_review_scope_history_and_project_totals(client):
    tid = new(client)
    op = uuid4()
    reply = events(send(client, tid, "Show coverage", op=op))[-1]["result"]
    assert reply["evaluation"]["output"]["state"] == "review"
    other = client.post("/api/projects", json={"name": "Another", "template": "grind"}).json()["id"]
    path = f"/api/projects/grind/chats/{tid}/reviews/{op}"
    body = {"verdict": "revise", "expected_seq": 0}
    assert client.post(path.replace("/grind/", "/" + other + "/"), json=body).status_code == 404
    assert client.post(path, json={**body, "lesson": "cause"}).status_code == 409
    assert (
        client.post(path, json=body, headers={"origin": "https://example.org"}).status_code == 403
    )
    assert client.post(path, json=body).status_code == 200
    assert client.post(path, json=body).status_code == 409
    own = client.get("/api/workspace?thread=" + tid).json()
    assert own["checks"]["revise"] == 1 and own["checks"]["recent"][0]["id"] == str(op)
    assert own["history"][0]["result"] == reply
    foreign = client.get("/api/workspace?project=" + other).json()["checks"]
    assert foreign["total"] == 0 and not foreign["recent"]


def test_guided_planning_requires_review_before_saving(client):
    initial = client.get("/api/workspace").json()
    start = client.post(
        "/api/planning/clarify", json={"text": "How can we improve AI visibility for Grind?"}
    ).json()
    assert start["values"]["brand"] == "Grind"
    assert start["values"]["platforms"] == []
    assert set(start["missing"]) == {"item", "market", "audience", "behaviour", "platforms"}
    intake = client.get("/api/planning/example").json()
    scope = client.post("/api/planning/clarify", json=intake).json()["values"]
    assert scope["market"] == "UK" and len(scope["platforms"]) == 4
    spec = {"name": "UK discovery", "intake": intake, "scope": scope}
    preview = client.post("/api/planning/preview", json=spec).json()
    plan = preview["plan"]
    assert len(plan["inventory"]) == 4 and len(plan["tracks"]) == 4
    assert "ocado" not in json.dumps(plan).lower()
    assert plan["missing"] == [] and plan["slots"] == 2
    payload = {**spec, "revision": preview["revision"], "approved": True}
    assert (
        client.post("/api/planning/approve", json={**payload, "approved": False}).status_code == 422
    )
    assert (
        client.post(
            "/api/planning/approve", json={**payload, "scope": {**scope, "market": "IE"}}
        ).status_code
        == 409
    )
    assert client.get("/api/workspace").json()["projects"] == initial["projects"]
    pid = client.post("/api/planning/approve", json=payload).json()["id"]
    saved = client.get("/api/workspace?project=" + pid).json()
    assert saved["strategy"] == plan
    assert saved["campaign"]["documents"][0]["text"] == intake["text"].strip()
    assert {s["surface"] for s in saved["plan"].values()} == {"ChatGPT Search", "Meta Muse"}
    assert saved["coverage"]["reviewed"] == 0 and saved["knowledge"]["sources"] == []
    answer = events(send(client, new(client, pid), "Show the campaign plan", pid))[-1]["result"]
    assert answer["report"]["strategy"] == plan
    assert answer["skills"][0]["id"] == "campaign_planning"
    assert client.get("/api/workspace").json()["campaign"] == initial["campaign"]


def test_guided_scope_respects_selected_platforms(client):
    intake = {
        "text": "Brand: Field\nProduct: Shoes\nMarket: IE\nAudience: Runners\nBehavior: Price sensitive\nGoal: Test fit\nPlatforms: Google AI Overviews"
    }
    scope = client.post("/api/planning/clarify", json=intake).json()["values"]
    spec = {"name": "Footwear", "intake": intake, "scope": scope}
    plan = client.post("/api/planning/preview", json=spec).json()["plan"]
    assert [t["name"] for t in plan["tracks"]] == ["Google AI Overviews"]
    assert plan["slots"] == 0 and "Grind" not in json.dumps(plan)
    for change in [
        {"question": "Is Field suitable?"},
        {"platforms": []},
        {"platforms": ["A"]},
        {"platforms": ["Meta Muse"] * 2},
        {"market": " "},
    ]:
        assert (
            client.post(
                "/api/planning/preview", json={**spec, "scope": {**scope, **change}}
            ).status_code
            == 422
        )

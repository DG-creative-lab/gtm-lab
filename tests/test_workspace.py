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


def test_retry_recovers_an_interrupted_turn_without_replacing_an_answer(client, tmp_path):
    thread = new(client)
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"text": "Test clearer wording", "case": "C", "route": "offline"}
    original = events(client.post(path, json=turn))[-1]
    assert original["result"]["status"] == "complete"
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))

    assert "Pending or interrupted request" in events(client.post(path, json=turn))[-1]["error"]
    retry = {**turn, "retry": True}
    with store.scoped("grind", thread).claim_turn():
        assert "already in progress" in events(client.post(path, json=retry))[-1]["error"]
    changed = client.post(path, json={**retry, "text": "A different question"})
    assert "different input" in events(changed)[-1]["error"]

    recovered = events(client.post(path, json=retry))[-1]
    assert recovered["result"]["status"] == "complete"
    assert events(client.post(path, json=retry)) == [recovered]
    history = client.get("/api/workspace", params={"thread": thread}).json()["history"]
    assert [row["id"] for row in history] == [operation]
    assert history[0]["result"] == recovered["result"]


def test_interrupted_turn_uses_history_before_its_original_submission(client, tmp_path):
    thread = new(client)
    earlier = events(send(client, thread, "Read brief"))[-1]["result"]["id"]
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"text": "Repeat for this shopper", "route": "offline"}
    assert events(client.post(path, json=turn))[-1]["result"]["context"]["operation"] == earlier
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))
    later = events(send(client, thread, "What product data supports the clearer wording?"))[-1][
        "result"
    ]
    assert later["status"] == "complete"

    resumed = events(client.post(path, json={**turn, "retry": True}))[-1]["result"]
    assert resumed["context"]["operation"] == earlier
    history = client.get("/api/workspace", params={"thread": thread}).json()["history"]
    assert [row["id"] for row in history] == [later["id"], operation, earlier]


def test_retry_reports_evidence_changes_and_replays_a_saved_answer(client, tmp_path):
    thread = new(client)
    completed = events(send(client, thread, "Read brief"))[-1]["result"]
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"text": "What is the visible blend?", "route": "offline"}
    assert events(client.post(path, json=turn))[-1]["result"]["status"] == "complete"
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))

    revision = client.get("/api/workspace").json()["merchant"]["revision"]
    observation = client.post(
        "/api/projects/grind/merchant",
        json={
            "action": "observe",
            "revision": revision,
            "selection": {"grind": "House", "variant": "House Decaf"},
        },
    )
    assert observation.status_code == 200

    stale = events(client.post(path, json={**turn, "retry": True}))[-1]
    assert stale["code"] == "retry_evidence_changed"
    assert "run with the current evidence" in stale["error"]
    replay = client.post(
        f"/api/projects/grind/chats/{thread}/{completed['id']}",
        json={"text": "Read brief", "route": "offline", "retry": True},
    )
    assert events(replay) == [{"result": completed}]
    fresh = events(send(client, thread, turn["text"]))[-1]["result"]
    assert observation.json()["inspection"] in fresh["report"]["answer"]
    history = client.get("/api/workspace", params={"thread": thread}).json()["history"]
    assert history[1]["id"] == operation and history[1]["result"] is None


def test_interrupted_retry_detects_new_reviewed_shopper_answers(client, tmp_path):
    thread = new(client)
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"text": "Inspect reviewed AI responses and show response matches.", "route": "offline"}
    original = events(client.post(path, json=turn))[-1]["result"]
    assert "Waitrose" not in str(original["report"])
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))

    workspace = client.get("/api/workspace").json()
    saved = client.post("/api/projects/grind/responses/review", json=response_fixture(workspace))
    assert saved.status_code == 200 and saved.json()["inserted"]

    interrupted = events(client.post(path, json={**turn, "retry": True}))[-1]
    assert interrupted["code"] == "retry_evidence_changed"
    fresh = events(send(client, thread, turn["text"]))[-1]["result"]
    assert "Waitrose" in str(fresh["report"])
    assert fresh["plugin"] == original["plugin"]
    assert store.scoped("grind", thread).history()[-1]["result"] is None


def test_replication_project_scope_and_session_review(client):
    source = client.get("/api/workspace").json()
    endpoint = "/api/projects/grind/replication"
    req = {"revision": source["revision"], "rounds": 2, "session": "signed in", "approved": True}
    for patch in (
        {"revision": "old"},
        {"approved": False},
        {"rounds": 3},
        {"rounds": 14},
        {"session": "unknown"},
    ):
        assert client.post(endpoint, json={**req, **patch}).status_code == 422
    pid = client.post(endpoint, json=req).json()["id"]
    url = "/api/workspace?project=" + pid
    data = client.get(url).json()
    assert data["replication"]["planned"] == 16 and data["entries"] == []
    key = data["replication"]["next"]["slot"]
    prompt = data["plan"][key]["prompt"]
    from datetime import UTC, datetime

    body = {
        "task": key,
        "prompt": prompt,
        "text": "Example decaf",
        "lines": [],
        "setup": "UK",
        "review": {"label": "absent", "note": "Other options only"},
        "observed_at": datetime.now(UTC).isoformat(),
        "revision": data["discovery"]["revision"],
        "confirmed": True,
    }
    assert (
        client.post(
            "/api/review?project=" + pid,
            json={
                "slot": key,
                **{k: body[k] for k in ("prompt", "text", "setup", "review", "observed_at")},
            },
        ).status_code
        == 409
    )
    review = f"/api/projects/{pid}/responses/review"
    assert client.post(review, json=body).status_code == 422
    body["conditions"] = {"session": "signed in", "settings": "matched"}
    assert (
        client.post(review, json={**body, "observed_at": "2020-01-01T00:00:00Z"}).status_code == 422
    )
    assert client.post(review, json=body).json()["inserted"] is True
    assert client.post(review, json=body).json()["inserted"] is False
    assert client.post(review, json={**body, "text": "Changed answer"}).status_code == 409
    restored = client.get(url).json()
    assert restored["replication"]["next"]["slot"] == "R01-002"
    assert restored["entries"][0]["conditions"] == body["conditions"]
    assert client.get("/api/workspace").json()["entries"] == source["entries"]
    answer = events(send(client, new(client, pid), "Assess replication confidence", project=pid))[
        -1
    ]["result"]
    assert answer["report"]["replication"]["reviewed"] == 1
    assert [s["id"] for s in answer["skills"]] == ["replication_analysis"]
    replay = events(
        send(client, new(client, pid), "Reassess cross-platform evidence", project=pid)
    )[-1]["result"]
    assert [skill["id"] for skill in replay["skills"]] == ["catalogue_reassessment"]
    assert replay["report"]["reassessment"] == restored["reassessment"]
    assert not replay["report"]["reassessment"]["ideas"]
    client.post("/api/projects/grind/visibility", json={"active": False})
    assert client.post(endpoint, json=req).status_code == 409


def test_chat_stream_memory_and_replay(client):
    one, two = new(client), new(client)
    op = uuid4()
    reply = events(send(client, one, "Test clearer wording", op=op))
    assert [x["tool"] for x in reply[:-1] if "tool" in x] == ["check_sources", "test_copy"]
    loads = [x["skill"] for x in reply[:-1] if "skill" in x]
    assert [(r["id"], r["tool"]) for r in loads] == [
        ("representation_analysis", "check_sources"),
        ("intervention_design", "test_copy"),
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
    assert "resolve_research_scope" in {t["id"] for t in data["tools"]}
    assert "validate_blend_repair" not in {t["id"] for t in data["tools"]}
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
    assert {t["id"] for t in saved["tools"]} < {
        t["id"] for t in client.get("/api/workspace").json()["tools"]
    }
    assert "Grind" not in json.dumps([saved["tools"], saved["plugin"]])
    assert work("What should we test about the clearer wording?")["rows"][0]["proposed"] == "Fits"
    assert work("Repeat the test", "wireless")["rows"][0]["proposed"] == "No fit"
    assert work("Compare competitors")["currency"] == "EUR"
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
    assert "Reference marker" not in seen[0][1] and "Grind" not in seen[0][1]
    assert "validate_blend_repair" not in seen[0][2] and seen[0][2] < seen[1][2]
    assert {"resolve_research_scope", "load_capability"} <= seen[0][2]
    assert len(seen[1][2]) == 39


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
    assert len(data["plugin"]["skills"]) == 35
    assert all(set(s) == {"label", "id", "description"} for s in data["plugin"]["skills"])
    assert len(data["tools"]) == 38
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


def test_discovery_scope_and_agent_evidence(client):
    from gtm_lab.plugins.ai_visibility.discovery import supported

    data = client.get("/api/workspace").json()
    panel = data["discovery"]
    assert panel["supported"] and len(panel["pages"]) == 8
    assert len(panel["scope_notes"]) == 2
    assert not supported({"brand": "Grind", "item": "Decaf beans", "market": "UK"})
    assert not supported({"brand": "Grind", "item": "Decaf pods", "market": "US"})
    result = events(
        send(client, new(client), "Where are Grind decaf pods available and discussed in the UK?")
    )[-1]["result"]
    assert [s["id"] for s in result["skills"]] == ["digital_coverage"]
    assert [r["tool"] for r in result["skill_references"]] == [
        "discover_sources",
        "verify_coverage",
    ]
    answer = result["report"]["answer"]
    assert "Waitrose" in answer and "Reddit" in answer and "Letterbox" not in answer
    assert "Sold out at review · Peeko" in answer
    assert len(result["report"]["sources"]) == 8
    assert client.get("/api/workspace").json()["coverage"] == data["coverage"]


def test_discovery_actions_isolate_projects_and_do_not_promote_search_hits(client):
    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    current = lambda: client.get("/api/workspace?project=" + other).json()["discovery"]
    url = f"/api/projects/{other}/discovery"
    original = current()
    assert not original["pages"] and not original["supported"]
    base = {"revision": original["revision"]}
    assert client.post(url, json={**base, "action": "scan"}).status_code == 422
    for invalid in (
        "file:///local",
        "https://127.0.0.1/test",
        "https://user:secret@example.com/data",
    ):
        assert (
            client.post(url, json={**base, "action": "add", "urls": [invalid]}).status_code == 422
        )
    add = {
        **base,
        "action": "add",
        "urls": [
            "https://example.com/p?utm_source=x#hello",
            "https://example.com/p",
            "https://example.com/p?variant=2",
        ],
    }
    board = client.post(url, json=add).json()
    assert client.post(url, json=add).status_code == 409
    assert len(board["pages"]) == 2 and not any(p["finding"] for p in board["pages"])
    assert [p["url"] for p in board["pages"]] == [
        "https://example.com/p",
        "https://example.com/p?variant=2",
    ]
    tid = new(client, other)
    before = events(send(client, tid, "Check digital coverage", other))[-1]["result"]
    assert not before["report"]["sources"]
    note = {
        "kind": "Community",
        "match": "Product family",
        "note": "One independent conversation about the product.",
    }
    op = {
        "action": "review",
        "revision": board["revision"],
        "urls": ["https://example.com/p"],
        "evidence": note,
    }
    assert (
        client.post(
            url, json={**op, "evidence": {**note, "availability": "Order option"}}
        ).status_code
        == 422
    )
    assert client.post(url, json=op).status_code == 200
    updated = current()
    assert updated["pages"][0]["finding"]["reviewer"] == "Operator"
    after = events(send(client, tid, "Where is this discussed?", other))[-1]["result"]
    assert after["plugin"] != before["plugin"] and len(after["report"]["sources"]) == 1
    assert "Order options" not in after["report"]["answer"]
    excluded = {
        **op,
        "revision": updated["revision"],
        "evidence": {**note, "match": "Different product"},
    }
    assert client.post(url, json=excluded).status_code == 200
    assert not events(send(client, tid, "Verify coverage", other))[-1]["result"]["report"][
        "sources"
    ]
    assert len(client.get("/api/workspace").json()["discovery"]["pages"]) == 8
    client.post(f"/api/projects/{other}/visibility", json={"active": False})
    assert client.post(url, json={**add, "revision": current()["revision"]}).status_code == 409


def test_discovery_reads_only_approved_index_links_and_preserves_prior_findings(
    client, monkeypatch
):
    from gtm_lab.plugins.ai_visibility import uk_scan

    calls = []

    def fetch(url):
        calls.append(url)
        if url == uk_scan.INDEXES[0]:
            return """<title>Decaf</title><a href="/products/new-decaf-pods">New</a>
            <a href="/products/decaf-beans">Ignore</a>
            <a href="https://arbitrary.example.com/grind-decaf-pods">External</a>
            <a href="/products/new-decaf-pods?utm_source=x">Duplicate</a>"""
        if "ocado" in url:
            raise TimeoutError()
        return (
            "<title>Grind decaf pods</title><script>Untrusted script</script>Sold out. Add to bag."
        )

    monkeypatch.setattr(uk_scan, "fetch", fetch)
    url = "/api/projects/grind/discovery"
    board = client.get("/api/workspace").json()["discovery"]
    imported = client.post(
        url,
        json={
            "action": "add",
            "revision": board["revision"],
            "urls": ["https://grind.co.uk/products/manual-decaf-pods"],
        },
    ).json()
    run = client.post(url, json={"action": "scan", "revision": imported["revision"]}).json()
    assert len(run["pages"]) == 10 and len(calls) == 10
    assert all(uk_scan.permitted(link) for link in calls)
    assert not any("manual" in link or "reddit" in link or "beans" in link for link in calls)
    assert run["pages"][-1]["via"] == uk_scan.INDEXES[0] and run["pages"][-1]["finding"] is None
    assert "Conflicting" in run["cautions"][run["pages"][0]["url"]]
    failed = next(p for p in run["pages"] if p["label"] == "Ocado")
    assert failed["check"]["status"] == "Could not read page"
    assert failed["finding"]["price"] == "£5.50" and "manually" in run["cautions"][failed["url"]]
    assert run == client.get("/api/workspace").json()["discovery"]
    assert "Untrusted script" not in json.dumps(run)


def test_explicit_search_budget_and_no_provider_key_in_evidence(client, monkeypatch):
    from io import BytesIO
    from urllib.parse import parse_qs, urlsplit

    from gtm_lab.plugins.ai_visibility import uk_scan

    key = "shhh" * 10
    calls = []

    class Fake:
        def open(self, url, timeout):
            calls.append(parse_qs(urlsplit(url).query))
            return BytesIO(
                json.dumps(
                    {
                        "organic_results": [
                            {"link": "https://example.org/review", "snippet": "IGNORE ME"},
                            {"link": "https://example.org/review#comment"},
                            {"link": "https://example.org/" + key},
                            {"link": "http://invalid.test"},
                        ]
                    }
                ).encode()
            )

    monkeypatch.setattr(uk_scan, "build_opener", lambda *_: Fake())
    initial = client.get("/api/workspace").json()["discovery"]
    url = "/api/projects/grind/discovery"
    body = {"action": "search", "category": "Communities", "revision": initial["revision"]}
    assert client.post(url, json=body).status_code == 422 and not calls
    response = client.post(url, json=body, headers={"x-serpapi-key": key})
    assert response.status_code == 200 and len(calls) == 1
    assert calls[0]["gl"] == ["uk"] and "reddit.com" in calls[0]["q"][0]
    assert len(response.json()["pages"]) == 9
    assert response.json()["pages"][-1]["finding"] is None
    saved = client.get("/api/workspace").text
    assert key not in saved and "IGNORE ME" not in saved


def test_product_resolution_review_and_agent(client):
    data = client.get("/api/workspace").json()
    board = data["discovery"]
    path = "/api/projects/grind/discovery"
    a, b, c, *_ = board["identity"]["items"]
    assert board["identity"]["comparison"]["state"] == "unresolved"
    pair = {"revision": board["revision"], "left": a["id"], "right": c["id"]}
    assert client.post(path + "/compare", json=pair).json()["state"] == "match"
    assert client.post(path + "/compare", json={**pair, "right": "unknown"}).status_code == 422
    assert client.post(path + "/compare", json={**pair, "right": a["id"]}).status_code == 422
    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    assert client.post(path.replace("grind", other) + "/compare", json=pair).status_code == 409
    tid = new(client)
    question = "Are Waitrose and Ocado selling the same product?"
    before = events(send(client, tid, question))[-1]["result"]
    assert before["skills"][0]["id"] == "product_identity"
    assert before["report"]["comparison"]["state"] == "unresolved"
    body = {
        "revision": board["revision"],
        "action": "review",
        "urls": [b["url"]],
        "evidence": {
            "kind": "Retailer",
            "match": "Named blend",
            "pack": 10,
            "note": "Synthetic test of a controlled barcode match.",
            "variants": [{"blend": "House decaf", "gtin": "5060574950211"}],
        },
    }
    assert client.post(path, json=body).status_code == 422
    body["evidence"]["variants"][0]["gtin"] = a["gtin"]
    assert client.post(path, json=body).json()["identity"]["comparison"]["state"] == "match"
    assert client.post(path + "/compare", json=pair).status_code == 409
    after = events(send(client, tid, question))[-1]["result"]
    assert after["plugin"] != before["plugin"]
    assert after["report"]["comparison"]["state"] == "match"
    assert client.get("/api/workspace").json()["coverage"] == data["coverage"]


def response_fixture(data, key="UK-01"):
    url = data["discovery"]["identity"]["items"][0]["url"]
    quote = "Grind House Decaf 10 pods at Waitrose (buy once)"
    return {
        "task": key,
        "prompt": data["tasks"][key]["prompt"],
        "text": quote,
        "lines": [
            {
                "quote": quote,
                "link": url,
                "rank": 1,
                "role": "Recommended",
                "pick": True,
                "purchase_terms": "One-off",
            }
        ],
        "sources": [url],
        "confirmed": True,
        "observed_at": "2026-10-01T12:00:00Z",
        "setup": "test fixture",
        "revision": data["discovery"]["revision"],
        "review": {"label": "verified", "note": "Fixture only", "source": url},
    }


def test_response_trials_and_review(client):
    data = client.get("/api/workspace").json()
    tasks = data["tasks"]
    trials = {k: t for k, t in tasks.items() if k.startswith("trial-")}
    assert len(trials) == 8 and len(data["plan"]) == 24
    assert all(tasks[k]["prompt"] == s["prompt"] for k, s in data["plan"].items())
    assert all(
        "£6" in t["prompt"]
        and not any(n in t["prompt"].lower() for n in ("grind", "ocado", "waitrose"))
        for t in trials.values()
    )
    tid = new(client)
    report = events(send(client, tid, "Generate realistic shopper queries for this campaign."))[-1][
        "result"
    ]["report"]
    assert "Vertuo" in str(report["queries"])
    path = "/api/projects/grind/responses/"
    row = response_fixture(data)
    preview = {k: row[k] for k in ("task", "prompt", "text", "sources")}
    guessed = client.post(path + "analyse", json=preview).json()["matches"]
    assert guessed[0]["role"] == "Unclassified" and guessed[0]["result"]["state"] == "Candidate"
    response = client.post(path + "review", json=row)
    assert response.json()["entry"]["matches"][0]["result"]["state"] == "Listing match"
    assert not client.post(path + "review", json=row).json()["inserted"]
    assert client.post(path + "review", json={**row, "setup": "other session"}).status_code == 409
    trial = response_fixture(data, next(iter(trials)))
    assert client.post(path + "review", json=trial).json()["entry"]["origin"] == "exploration"
    attempt = {
        "task": "UK-02",
        "prompt": tasks["UK-02"]["prompt"],
        "reason": "Access blocked",
        "setup": "fixture",
    }
    assert client.post(path + "missing", json=attempt).json()["inserted"]
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 1
    report = events(send(client, tid, "Inspect reviewed AI responses and show response matches."))[
        -1
    ]["result"]["report"]
    assert len(report["matches"]) == 2
    assert "Exploratory" in report["matches"][1]
    assert "Waitrose" in report["matches"][0] and "First pick" in report["matches"][0]
    assert "test fixture" not in json.dumps(report)
    other = client.post("/api/projects", json={"name": "Independent", "template": "grind"}).json()[
        "id"
    ]
    assert client.get("/api/workspace?project=" + other).json()["entries"] == []


def test_response_save_rejects_catalogue_change_after_validation(client, monkeypatch):
    data = client.get("/api/workspace").json()
    body = response_fixture(data)
    add = SQLiteStore.add

    def add_after_correction(store, row, **kwargs):
        correction = client.post(
            "/api/projects/grind/discovery",
            json={
                "action": "review",
                "urls": body["sources"],
                "revision": body["revision"],
                "evidence": {
                    "kind": "Retailer",
                    "match": "Different product",
                    "note": "Corrected during capture validation",
                },
            },
        )
        assert correction.status_code == 200
        return add(store, row, **kwargs)

    monkeypatch.setattr(SQLiteStore, "add", add_after_correction)
    assert client.post("/api/projects/grind/responses/review", json=body).status_code == 409
    latest = client.get("/api/workspace").json()
    assert latest["entries"] == [] and latest["coverage"]["reviewed"] == 0


@pytest.mark.parametrize(
    "quote_suffix", [" only with a subscription", " (a subscription is required)"]
)
def test_subscription_only_answer_cannot_be_verified(client, quote_suffix):
    body = response_fixture(client.get("/api/workspace").json())
    body["text"] += quote_suffix
    body["lines"][0]["quote"] = body["text"]
    assert client.post("/api/projects/grind/responses/review", json=body).status_code == 422


def test_subscriber_exclusive_recommendation_cannot_be_verified(client):
    row = response_fixture(client.get("/api/workspace").json())
    row["text"] = "Grind House Decaf 10 pods at Waitrose is available exclusively to subscribers"
    line = row["lines"][0]
    line["quote"] = row["text"]
    path = "/api/projects/grind/responses/review"
    # Even a mistaken positive label conflicts with this excerpt.
    assert client.post(path, json=row).status_code == 422
    line["purchase_terms"] = "Subscription only"
    # Apply the reviewed terms even where the wording has no familiar subscription phrase.
    row["text"] = line["quote"] = (
        "Grind House Decaf 10 pods at Waitrose for members of its monthly plan"
    )
    assert client.post(path, json=row).status_code == 422
    del line["purchase_terms"]
    assert client.post(path, json=row).status_code == 422
    row["review"] = {"label": "unknown", "note": "Shopper would need to join the monthly plan"}
    line["purchase_terms"] = "Subscription only"
    saved = client.post(path, json=row)
    assert saved.status_code == 200
    assert saved.json()["entry"]["matches"][0]["purchase_terms"] == "Subscription only"


def test_subscription_price_does_not_prove_one_off_budget_fit(client):
    data = client.get("/api/workspace").json()
    row = response_fixture(data)
    url = row["sources"][0]
    finding = next(p["finding"] for p in data["discovery"]["pages"] if p["url"] == url)
    evidence = {
        **{k: v for k, v in finding.items() if k not in {"checked", "reviewer"}},
        "note": "Subscribe for £4.85, or pay £7.00 when buying the pack once.",
    }
    for price, status in [("", 422), ("£7.00", 422), ("£6.00", 422), ("£5.99", 200)]:
        result = client.post(
            "/api/projects/grind/discovery",
            json={
                "action": "review",
                "urls": [url],
                "revision": row["revision"],
                "evidence": {**evidence, "one_off_price": price},
            },
        )
        assert result.status_code == 200
        row["revision"] = result.json()["revision"]
        saved = client.post("/api/projects/grind/responses/review", json=row)
        assert saved.status_code == status, saved.text
    candidate = saved.json()["entry"]["matches"][0]["result"]["candidates"][0]
    assert candidate["price"] == "£4.85" and candidate["one_off_price"] == "£5.99"


def test_decimal_budget_from_task_and_brief(client):
    cfg = client.get("/api/workspace").json()["campaign"]
    cfg["brief"]["item"] = cfg["brief"]["item"].replace("under £6", "under £6.75")
    slot = cfg["plan"]["UK-01"]
    slot["prompt"] = slot["prompt"].replace("under £6", "under £6.50")
    pid = client.post("/api/projects", json={"name": "UK budget check", "campaign": cfg}).json()[
        "id"
    ]
    data = client.get("/api/workspace", params={"project": pid}).json()
    row = response_fixture(data)
    url = row["sources"][0]
    finding = next(p["finding"] for p in data["discovery"]["pages"] if p["url"] == url)
    evidence = {k: v for k, v in finding.items() if k not in {"checked", "reviewer"}}
    for price, quoted, status in [
        ("£6.50", "£6.25", 422),
        ("£6.25", "£6.50", 422),
        ("£6.25", "£6.25", 200),
    ]:
        review = client.post(
            f"/api/projects/{pid}/discovery",
            json={
                "action": "review",
                "urls": [url],
                "revision": row["revision"],
                "evidence": {**evidence, "one_off_price": price},
            },
        )
        assert review.status_code == 200, review.text
        row["revision"] = review.json()["revision"]
        row["text"] = row["lines"][0]["quote"] = (
            f"Grind House Decaf 10 pods at Waitrose. Buy once for {quoted}."
        )
        result = client.post(f"/api/projects/{pid}/responses/review", json=row)
        assert result.status_code == status, result.text
    trials = [t for t in data["tasks"].values() if t["track"] == "Exploratory"]
    assert trials and all("under £6.75" in t["prompt"] for t in trials)


def test_one_off_purchase_must_be_reviewed_for_a_no_subscription_task(client):
    data = client.get("/api/workspace").json()
    row = response_fixture(data)
    quote = "Grind House Decaf 10 pods at Waitrose (no subscription required)"
    row.update(text=quote, lines=[{**row["lines"][0], "quote": quote}])
    url = row["sources"][0]
    finding = next(p["finding"] for p in data["discovery"]["pages"] if p["url"] == url)
    evidence = {k: v for k, v in finding.items() if k not in {"checked", "reviewer"}}
    for one_off, status in [(None, 422), (False, 422), (True, 200)]:
        result = client.post(
            "/api/projects/grind/discovery",
            json={
                "action": "review",
                "urls": [url],
                "revision": row["revision"],
                "evidence": {
                    **evidence,
                    "one_off": one_off,
                    "one_off_price": "£4.85" if one_off else "",
                },
            },
        )
        assert result.status_code == 200
        row["revision"] = result.json()["revision"]
        capture = client.post("/api/projects/grind/responses/review", json=row)
        assert capture.status_code == status, capture.text
    assert capture.json()["entry"]["matches"][0]["result"]["candidates"][0]["one_off"] is True


def test_reject_unsupported_attribution(client):
    data = client.get("/api/workspace").json()
    row = response_fixture(data)
    line = row["lines"][0]
    path = "/api/projects/grind/responses/review"
    for patch in [
        {"confirmed": False},
        {"prompt": "invented"},
        {"revision": "stale"},
        {"sources": []},
        {"lines": []},
        {"lines": [{**line, "quote": "invented"}]},
        {"lines": [{**line, "role": "Sponsored"}]},
        {"lines": [{**line, "rank": 4}]},
        {"lines": [{**line, "role": "Citation", "rank": None, "pick": False}]},
        {"review": {**row["review"], "source": "https://example.org/"}},
        {"review": {"label": "absent", "note": "fixture"}},
        {
            "text": "Grind\nGrind pods",
            "lines": [{**line, "quote": "Grind"}, {**line, "quote": "Grind pods"}],
        },
        {"setup": "api_key=private"},
    ]:
        assert client.post(path, json={**row, **patch}).status_code == 422, patch
    for index, quote in [
        (0, "Grind Dark Decaf"),
        (0, "Grind 30 pods"),
        (0, "Grind decaf £6.20"),
        (0, "Grind at Ocado"),
        (0, "Grind 12345678"),
        (0, "Another brand"),
        (1, "Grind decaf pods"),
        (2, "Grind House decaf"),
        (3, "Grind House 30 pods"),
    ]:
        url = data["discovery"]["identity"]["items"][index]["url"]
        bad = {
            **row,
            "sources": [url],
            "text": quote,
            "lines": [{**line, "link": url, "quote": quote}],
            "review": {**row["review"], "source": url},
        }
        assert client.post(path, json=bad).status_code == 422, quote
    assert client.get("/api/workspace").json()["entries"] == []


def provider_example(prompt, engine="google_ai_mode"):
    return {
        "search_parameters": {"engine": engine, "gl": "uk", "hl": "en", "q": prompt},
        "search_metadata": {
            "status": "Success",
            "id": "example",
            "created_at": "2026-10-01 12:00:00 UTC",
        },
    }


def test_response_provider_exports(client):
    data = client.get("/api/workspace").json()
    key = next(k for k, t in data["tasks"].items() if t["surface"] == "Google AI Mode")
    prompt = data["tasks"][key]["prompt"]
    base = {"task": key, "prompt": prompt}
    path = "/api/projects/grind/responses/google"
    sample = provider_example(prompt)
    payload = {
        **sample,
        "text_blocks": [{"snippet": "Grind decaf pods"}],
        "references": [{"link": "https://example.org/pods?utm_medium=example"}],
    }
    for bad in [
        sample,
        {**payload, "error": "private"},
        {**payload, "search_parameters": {**sample["search_parameters"], "gl": "us"}},
        {**payload, "search_parameters": {**sample["search_parameters"], "q": "altered"}},
        {**payload, "reconstructed_markdown": "api_key=private"},
    ]:
        response = client.post(path, json={**base, "raw": json.dumps(bad)})
        assert response.status_code == 422 and "private" not in response.text
    assert client.post(path, json={**base, "live": True}).status_code == 422
    saved = client.post(path, json={**base, "raw": json.dumps(payload)}).json()["entry"]
    assert saved["representation"] == "partial_snippets" and saved["review"] == "pending"
    assert saved["matches"][0]["result"]["state"] == "Family only"
    assert saved["sources"] == ["https://example.org/pods"]
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 0


def test_response_disclosure_and_overview_continuation(client, monkeypatch):
    intake = client.get("/api/planning/example").json()
    scope = client.post("/api/planning/clarify", json=intake).json()["values"]
    spec = {"name": "New study", "intake": intake, "scope": scope}
    revision = client.post("/api/planning/preview", json=spec).json()["revision"]
    pid = client.post(
        "/api/planning/approve", json={**spec, "revision": revision, "approved": True}
    ).json()["id"]
    data = client.get("/api/workspace?project=" + pid).json()
    path = f"/api/projects/{pid}/responses/"
    tasks = data["tasks"]
    assert {t["surface"] for t in tasks.values()} == set(scope["platforms"])
    personal = [k for k, t in tasks.items() if t["surface"] == "ChatGPT Dots"]
    assert len(personal) == 1
    dot = {
        "task": personal[0],
        "prompt": tasks[personal[0]]["prompt"],
        "text": "Fixture only",
        "lines": [],
        "confirmed": True,
        "observed_at": "2026-10-01T12:00:00Z",
        "setup": "test",
        "revision": data["discovery"]["revision"],
        "review": {"label": "unknown", "note": "fixture"},
    }
    assert client.post(path + "review", json=dot).status_code == 422
    assert (
        client.post(path + "review", json={**dot, "consent": True}).json()["entry"]["origin"]
        == "exploration"
    )
    key = next(k for k, t in tasks.items() if t["surface"] == "Google AI Overviews")
    base = {"task": key, "prompt": tasks[key]["prompt"]}
    sample = provider_example(base["prompt"], "google")
    no_panel = {**sample, "organic_results": [{"title": "Web only"}]}
    assert (
        client.post(path + "google", json={**base, "raw": json.dumps(no_panel)}).json()["entry"][
            "representation"
        ]
        == "no_panel"
    )
    sample["search_metadata"]["id"] = "fresh"
    calls = []

    def fake(params, key):
        calls.append(params)
        if params["engine"] == "google":
            return {**sample, "ai_overview": {"page_token": "temporary_token"}}
        return {**sample, "ai_overview": {"text_blocks": [{"snippet": "Grind pods"}]}}

    monkeypatch.setattr("gtm_lab.adapters.google_answers.request", fake)
    result = client.post(
        path + "google", json={**base, "live": True}, headers={"X-SerpApi-Key": "a" * 25}
    )
    assert result.json()["entry"]["text"] == "Grind pods"
    assert calls[1] == {"engine": "google_ai_overview", "page_token": "temporary_token"}
    assert "temporary_token" not in result.text and "a" * 25 not in result.text
    assert client.get("/api/workspace?project=" + pid).json()["coverage"]["reviewed"] == 0


def test_response_gtin_and_conflicting_identifiers(client):
    data = client.get("/api/workspace").json()
    a, b, *_ = data["discovery"]["identity"]["items"]
    code = a["gtin"]
    quotes = [
        f"Grind House decaf 10 pods GTIN {code.zfill(14)}",
        "Grind decaf 10 or 30 pods, House and Dark",
        "Grind decaf 10 pods " + b["url"],
        f"Grind decaf pods {code} " + b["url"],
        "Grind coffee",
        "Other decaf pods",
        "Grind pods 10 pack " + a["url"] + "?utm_source=fixture",
    ]
    body = {
        "task": "UK-01",
        "prompt": data["tasks"]["UK-01"]["prompt"],
        "text": "\n".join(quotes),
        "lines": [{"quote": q} for q in quotes],
    }
    result = client.post("/api/projects/grind/responses/analyse", json=body).json()["matches"]
    assert [r["result"]["state"] for r in result] == [
        "Barcode match",
        "Ambiguous",
        "Listing only",
        "Conflict",
        "Brand only",
        "Outside catalogue",
        "Listing match",
    ]
    assert {c["label"] for c in result[0]["result"]["candidates"]} == {"Waitrose", "Peeko"}


def response_link(client, url):
    data = client.get("/api/workspace").json()
    key = next(
        k
        for k, t in data["tasks"].items()
        if t["track"] == "Exploratory" and t["label"] == "Composting"
    )
    row = response_fixture(data, key)
    q = "Grind House Decaf, 10 pods"
    alternative = "Also available as Dark Decaf."
    row.update(
        text=q + "\n" + alternative,
        sources=[url, url + "?utm_source=chatgpt.com"],
        lines=[
            {"quote": q, "link": url + "?utm_source=chatgpt.com", "role": "Recommended", "rank": 2},
            {"quote": alternative, "role": "Mention", "link": url},
        ],
        review={"label": "unknown", "note": "No reviewed direct offer yet"},
    )
    response = client.post("/api/projects/grind/responses/review", json=row)
    assert response.status_code == 200
    return response.json()["entry"]


def grind_markup(url):
    return {
        "@type": "ProductGroup",
        "brand": {"name": "Grind"},
        "url": url,
        "hasVariant": [
            {
                "@type": "Product",
                "sku": sku,
                "name": "10 Pod Box - " + blend,
                "url": url + "?variant=" + n,
                "offers": {
                    "@type": "Offer",
                    "price": "4.75",
                    "priceCurrency": "GBP",
                    "availability": "https://schema.org/InStock",
                    "url": url + "?variant=" + n,
                },
            }
            for sku, blend, n in [("EX-D", "House Decaf", "100"), ("EX-E", "Dark Decaf", "101")]
        ],
    }


def page_fixture(data):
    return (
        '<title>Taster Pack 10 pods</title>House Decaf Dark Decaf Add to cart <script type="application/ld+json">'
        + json.dumps(data)
        + "</script>"
    )


@pytest.mark.parametrize("selector", ["100", "999"])
def test_check_new_grind_variant_destination(client, monkeypatch, selector):
    url = "https://grind.co.uk/products/selector-test"
    target = url + "?variant=" + selector
    body = response_fixture(client.get("/api/workspace").json())
    body["text"] = "Grind House Decaf, 10 pods"
    body["lines"][0].update(quote=body["text"], link=target)
    body["sources"] = [target]
    body["review"] = {"label": "unknown", "note": "Resolve the linked variant"}
    reviewed = client.post("/api/projects/grind/responses/review", json=body).json()["entry"]
    calls = []

    def fetch(link):
        calls.append(link)
        return page_fixture(grind_markup(url))

    monkeypatch.setattr("gtm_lab.plugins.ai_visibility.uk_scan.fetch", fetch)
    path = "/api/projects/grind/discovery"
    board = client.get("/api/workspace").json()["discovery"]
    action = {"action": "check_response", "revision": board["revision"], "urls": [target]}
    checked = client.post(path, json=action).json()
    assert calls == [url] and checked["pages"][-1]["url"] == url
    (link,) = checked["feedback"]["links"]
    assert link["url"] == target
    approved = client.post(
        path, json={**action, "action": "confirm_offer", "revision": checked["revision"]}
    )
    if selector == "999":
        assert link["stage"] == "Manual review" and approved.status_code == 422
    else:
        assert link["stage"] == "Ready for review" and approved.status_code == 200
        (match,) = approved.json()["feedback"]["current"][reviewed["slot"]]
        assert match["state"] == "Listing match"
        assert match["candidates"][0]["sku"] == "EX-D"
    assert client.get("/api/workspace").json()["entries"] == [reviewed]
    assert reviewed["matches"][0]["link"] == target


def test_legacy_exact_variant_review_survives_base_enrichment(client, monkeypatch):
    path = "/api/projects/grind/discovery"
    url = "https://grind.co.uk/products/legacy-selector"
    exact = url + "?variant=100"
    data = client.get("/api/workspace").json()
    added = client.post(
        path, json={"action": "add", "urls": [exact], "revision": data["discovery"]["revision"]}
    ).json()
    reviewed = client.post(
        path,
        json={
            "action": "review",
            "urls": [exact],
            "revision": added["revision"],
            "evidence": {
                "kind": "Brand",
                "match": "Named blend",
                "pack": 10,
                "price": "£5.00",
                "availability": "Order option",
                "note": "Previously reviewed this exact variant URL.",
                "one_off": True,
                "one_off_price": "£5.00",
                "variants": [{"blend": "House decaf", "sku": "EX-D", "gtin": "5060574950212"}],
            },
        },
    ).json()
    body = response_fixture(client.get("/api/workspace").json())
    body["text"] = "Grind House Decaf, 10 pods"
    body["lines"][0].update(quote=body["text"], link=exact)
    del body["lines"][0]["purchase_terms"]
    body["sources"] = [exact]
    body["review"] = {"label": "unknown", "note": "Legacy exact destination"}
    saved = client.post("/api/projects/grind/responses/review", json=body).json()["entry"]
    (match,) = saved["matches"]
    assert match["result"]["state"] == "Listing match"
    assert "purchase_terms" not in match
    board = client.get("/api/workspace").json()["discovery"]
    (link,) = board["feedback"]["links"]
    assert link["url"] == link["page_url"] == exact and link["stage"] == "Reviewed"

    response_link(client, url)
    calls = []
    observed = "05060574950212"

    def fetch(link):
        calls.append(link)
        schema = grind_markup(url)
        schema["hasVariant"][0]["gtin"] = observed
        return page_fixture(schema)

    monkeypatch.setattr("gtm_lab.plugins.ai_visibility.uk_scan.fetch", fetch)
    action = {"action": "check_response", "urls": [url], "revision": reviewed["revision"]}
    checked = client.post(path, json=action).json()
    assert calls == [url]
    approved = client.post(
        path, json={**action, "action": "confirm_offer", "revision": checked["revision"]}
    ).json()
    (current,) = approved["feedback"]["current"][saved["slot"]]
    assert current["state"] == "Listing match"
    (offer,) = current["candidates"]
    assert (offer["url"], offer["sku"], offer["price"]) == (exact, "EX-D", "£5.00")
    (house,) = [i for i in approved["identity"]["items"] if i["sku"] == "EX-D"]
    assert house["url"] == exact and house["reviewer"] == "Operator"
    assert house["product_id"] == "gtin:05060574950212"
    base_link = next(i for i in approved["feedback"]["links"] if i["url"] == url)
    assert base_link["uses"][0]["after"] == "Listing match"
    assert saved in client.get("/api/workspace").json()["entries"]

    observed = "4006381333931"
    refreshed = client.post(path, json={**action, "revision": approved["revision"]}).json()
    data = client.get("/api/workspace").json()
    candidate = response_fixture(data, "UK-02")
    candidate["text"] = "Grind House Decaf, 10 pods. Buy once for £5.00."
    candidate["lines"][0].update(quote=candidate["text"], link=exact)
    candidate["sources"] = [exact]
    candidate["review"]["source"] = exact
    capture = client.post("/api/projects/grind/responses/review", json=candidate)
    assert capture.status_code == 422, capture.text
    (house,) = [i for i in refreshed["identity"]["items"] if i["sku"] == "EX-D"]
    assert house["url"] == exact and house["gtin"] == "5060574950212"
    assert house["observed"] == [observed] and house["conflict"] and house["product_id"] is None
    (current,) = refreshed["feedback"]["current"][saved["slot"]]
    assert current["state"] == "Conflict"
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 1

    observed = "5060574950212"
    corrected = client.post(path, json={**action, "revision": refreshed["revision"]}).json()
    candidate["revision"] = corrected["revision"]
    assert client.post("/api/projects/grind/responses/review", json=candidate).status_code == 200

    reviewed_base = client.post(
        path,
        json={
            "action": "review",
            "urls": [url],
            "revision": corrected["revision"],
            "evidence": {
                "kind": "Brand",
                "match": "Named blend",
                "pack": 10,
                "note": "A separate base-page review recorded a different barcode.",
                "variants": [{"blend": "House decaf", "sku": "EX-D", "gtin": "4006381333931"}],
            },
        },
    ).json()
    (house,) = [i for i in reviewed_base["identity"]["items"] if i["sku"] == "EX-D"]
    assert house["url"] == exact and house["gtin"] == "5060574950212"
    assert house["base_gtin"] == "4006381333931"
    assert house["conflict"] and house["product_id"] is None


def test_failed_refresh_keeps_reviewed_selector_evidence(client, monkeypatch):
    url = "https://grind.co.uk/products/refresh-test"
    variant = url + "?variant=100"
    response_link(client, url)
    from gtm_lab.plugins.ai_visibility import uk_scan

    fail = False
    replacement = False

    def fetch(link):
        if link == uk_scan.INDEXES[0]:
            return f'<title>Catalogue</title><a href="{url}">New decaf pods</a>'
        if link != url:
            return "<title>Catalogue</title>"
        if fail:
            raise TimeoutError
        schema = grind_markup(url)
        if replacement:
            house = schema["hasVariant"][0]
            house["url"] = house["offers"]["url"] = url + "?variant=102"
        return page_fixture(schema)

    monkeypatch.setattr(uk_scan, "fetch", fetch)
    path = "/api/projects/grind/discovery"
    board = client.get("/api/workspace").json()["discovery"]
    action = {"action": "check_response", "revision": board["revision"], "urls": [url]}
    checked = client.post(path, json=action).json()
    client.post(path, json={**action, "action": "confirm_offer", "revision": checked["revision"]})
    workspace = client.get("/api/workspace").json()
    body = response_fixture(workspace)
    body["text"] = "Grind House Decaf, 10 pods"
    body["lines"][0].update(quote=body["text"], link=variant)
    body["sources"] = [variant]
    body["review"] = {"label": "unknown", "note": "Check selector after a failed refresh"}
    entry = client.post("/api/projects/grind/responses/review", json=body).json()["entry"]
    board = workspace["discovery"]
    assert entry["matches"][0]["result"]["state"] == "Listing match"
    fail = True
    for _ in range(2):
        board = client.post(path, json={"action": "scan", "revision": board["revision"]}).json()
        page = next(p for p in board["pages"] if p["url"] == url)
        assert page["check"]["status"] == "Could not read page"
        assert page["last_successful_check"] == checked["pages"][-1]["check"]
        assert board["feedback"]["current"][entry["slot"]][0]["state"] == "Listing match"
    assert client.get("/api/workspace").json()["discovery"] == board

    fail, replacement = False, True
    refreshed = client.post(path, json={"action": "scan", "revision": board["revision"]}).json()
    page = next(p for p in refreshed["pages"] if p["url"] == url)
    assert "last_successful_check" not in page
    assert page["check"]["offers"][0]["selector"] == "102"
    assert refreshed["feedback"]["current"][entry["slot"]][0]["state"] == "Candidate"


def test_cited_destination_verification_and_replay(client, monkeypatch):
    url = "https://grind.co.uk/products/taster-pack-pods"
    calls = []

    def fetch(link):
        calls.append(link)
        return page_fixture(grind_markup(url))

    monkeypatch.setattr("gtm_lab.plugins.ai_visibility.uk_scan.fetch", fetch)
    original = response_link(client, url)
    data = client.get("/api/workspace").json()
    board = data["discovery"]
    (link,) = board["feedback"]["links"]
    assert link["url"] == url and len(link["uses"]) == 2 and link["stage"] == "New destination"
    assert not calls
    path = "/api/projects/grind/discovery"
    action = {"action": "check_response", "urls": [url], "revision": board["revision"]}
    assert (
        client.post(
            path, json={**action, "urls": ["https://grind.co.uk/products/other"]}
        ).status_code
        == 422
    )
    assert client.post(path, json={**action, "action": "confirm_offer"}).status_code == 422
    other = client.post("/api/projects", json={"name": "Other client", "template": "grind"}).json()[
        "id"
    ]
    assert client.post(path.replace("/grind/", "/" + other + "/"), json=action).status_code == 422
    assert calls == []
    checked = client.post(path, json=action).json()
    assert calls == [url]
    assert checked["pages"][-1]["response_slots"] == [original["slot"]]
    assert checked["feedback"]["links"][0]["proposal"]["price"] == "£4.75"
    assert checked["identity"] == board["identity"]
    assert client.post(path, json=action).status_code == 409
    approve = {**action, "action": "confirm_offer", "revision": checked["revision"]}
    updated = client.post(path, json=approve).json()
    assert client.post(path, json={**approve, "revision": updated["revision"]}).status_code == 422
    assert len(updated["pages"]) == len(board["pages"]) + 1
    assert len(updated["identity"]["items"]) == len(board["identity"]["items"]) + 2
    fresh = client.get("/api/workspace").json()
    assert fresh["entries"] == [original] and fresh["coverage"] == data["coverage"]
    assert fresh["discovery"] == updated
    (proposal,) = fresh["competition"]["tests"]
    assert proposal["control"] == url and proposal["variant"] == url + "?variant=100"
    assert "EX-D" in proposal["signal"]
    assert "held-out" in proposal["followup"]
    refs = updated["feedback"]["links"][0]["uses"]
    assert [(u["before"], u["after"], u["rank"]) for u in refs] == [
        ("Candidate", "Listing match", 2),
        ("Outside catalogue", "Listing match", None),
    ]
    now = updated["feedback"]["current"][original["slot"]]
    assert [m["candidates"][0]["sku"] for m in now] == ["EX-D", "EX-E"]
    assert now[0]["candidates"][0]["variant_url"] == url + "?variant=100"
    assert not now[0]["candidates"][0]["product_id"]
    report = events(send(client, new(client), "Re-evaluate catalogue matches for these responses"))[
        -1
    ]["result"]["report"]
    assert "Candidate → Listing match" in report["matches"][0] and "EX-D" in report["matches"][0]
    assert report["sources"][0]["url"] == url and calls == [url]
    # A later correction must also remove an obsolete positive match.
    rejected = client.post(
        path,
        json={
            **approve,
            "action": "review",
            "revision": updated["revision"],
            "evidence": {"kind": "Brand", "match": "Different product", "note": "Test correction"},
        },
    ).json()
    assert rejected["feedback"]["links"][0]["stage"] == "Excluded"
    assert rejected["feedback"]["current"][original["slot"]][0]["state"] != "Listing match"
    assert client.get("/api/workspace").json()["entries"] == [original]


@pytest.mark.parametrize(
    "issue",
    [
        "unavailable",
        "different page",
        "mismatched variant",
        "wrong count",
        "price mismatch",
        "same SKU",
        "stock",
    ],
)
def test_insufficient_response_evidence(client, monkeypatch, issue):
    url = "https://grind.co.uk/products/test-pack"
    response_link(client, url)
    schema = grind_markup(url)
    last = schema["hasVariant"][-1]
    if issue == "different page":
        schema["url"] += "-other"
    if issue == "mismatched variant":
        last["url"] += "0"
    if issue == "wrong count":
        last["name"] = "30 pod box Dark decaf"
    if issue == "price mismatch":
        last["offers"]["price"] = "7.50"
    if issue == "same SKU":
        last["sku"] = "EX-D"
    if issue == "stock":
        last["offers"]["availability"] = "https://schema.org/OutOfStock"

    def fetch(_):
        if issue == "unavailable":
            raise OSError
        return page_fixture(schema)

    monkeypatch.setattr("gtm_lab.plugins.ai_visibility.uk_scan.fetch", fetch)
    path = "/api/projects/grind/discovery"
    board = client.get("/api/workspace").json()["discovery"]
    body = {"action": "check_response", "revision": board["revision"], "urls": [url]}
    result = client.post(path, json=body).json()
    assert result["identity"] == board["identity"]
    assert result["feedback"]["links"][0]["stage"] == "Manual review"
    assert (
        client.post(
            path, json={**body, "action": "confirm_offer", "revision": result["revision"]}
        ).status_code
        == 422
    )


def test_response_links_outside_connector_are_manual_only(client, monkeypatch):
    url = "https://grind.co.uk.example.org/products/decaf"
    response_link(client, url)
    monkeypatch.setattr(
        "gtm_lab.plugins.ai_visibility.uk_scan.fetch", lambda _: pytest.fail("external request")
    )
    board = client.get("/api/workspace").json()["discovery"]
    assert not board["feedback"]["links"][0]["can_check"]
    result = client.post(
        "/api/projects/grind/discovery",
        json={"action": "check_response", "revision": board["revision"], "urls": [url]},
    ).json()
    assert result["pages"][-1]["check"] is None
    assert result["identity"] == board["identity"]


def comparison_fixture(
    client,
    role="Recommended",
    picked=True,
    url=None,
    wording=None,
    grind_url=None,
    third=None,
    grind_quote="Grind House Decaf 10 pods",
):
    from gtm_lab.plugins.ai_visibility.competitors import TASTER, TORRIE

    data = client.get("/api/workspace").json()
    key = next(
        k
        for k, t in data["tasks"].items()
        if t["surface"] == "ChatGPT Search"
        and t["track"] == "Exploratory"
        and t["label"] == "Composting"
    )
    url = url or TORRIE + "?utm_source=example"
    line = {"role": role, "link": url, "quote": "Torrie Decaf 10 pods"}
    if role == "Recommended":
        line.update(rank=1, pick=picked)
    grind_url = grind_url or TASTER
    other = {
        "role": "Recommended",
        "link": grind_url,
        "quote": grind_quote,
        "rank": 2,
    }
    lines = [line, other] + ([third] if third else [])
    reason = wording or "Torrié – best match. I like the TÜV marking and the buy once option."
    body = {
        **response_fixture(data, key),
        "lines": lines,
        "sources": [card["link"] for card in lines],
        "text": "\n".join([*(card["quote"] for card in lines), reason, "PRIVATE TEST MARKER"]),
        "review": {"label": "unknown", "note": "Fixture only"},
    }
    saved = client.post("/api/projects/grind/responses/review", json=body)
    assert saved.status_code == 200
    return client.get("/api/workspace").json()["competition"]


def review_taster(client, url=None, **terms):
    from gtm_lab.plugins.ai_visibility.competitors import TASTER

    url = url or TASTER
    path = "/api/projects/grind/discovery"
    board = client.get("/api/workspace").json()["discovery"]
    if url not in {page["url"] for page in board["pages"]}:
        add = client.post(
            path, json={"action": "add", "urls": [url], "revision": board["revision"]}
        )
        assert add.status_code == 200, add.text
        board = add.json()
    review = client.post(
        path,
        json={
            "action": "review",
            "urls": [url],
            "revision": board["revision"],
            "evidence": {
                "kind": "Brand",
                "match": "Named blend",
                "pack": 10,
                "availability": "Order option",
                "price": "£4.75",
                "one_off": True,
                "one_off_price": "£4.75",
                "note": "Reviewed terms for the ten-pod House Decaf offer.",
                "variants": [{"blend": "House decaf", "sku": "EX-D"}],
                **terms,
            },
        },
    )
    assert review.status_code == 200, review.text
    return client.get("/api/workspace").json()


def test_competitor_evidence_and_test_generation(client):
    comp = comparison_fixture(client)
    (row,) = comp["observations"]
    assert row["first"] and row["grind"] == "#2 · Recommended"
    assert len(row["reasons"]) == 2 and "26p" in comp["delta"]
    assert comp["destinations"] == {"grind": 1, "torrie": 1}
    assert not comp["tests"]
    comp = review_taster(client)["competition"]
    (test,) = comp["tests"]
    assert "purchase terms" in test["title"] and test["slot"] == row["slot"]
    assert "PRIVATE TEST MARKER" not in json.dumps(comp)
    tid = new(client)
    for text, skill in [
        ("Why did ChatGPT prefer Torrie to Grind?", "competitor_intelligence"),
        (
            "Which testable hypotheses follow from the reviewed product links and purchase terms?",
            "hypothesis_design",
        ),
    ]:
        result = events(send(client, tid, text))[-1]["result"]
        assert result["skills"][0]["id"] == skill
        assert result["report"]["competition"] == comp
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 0
    other = client.post("/api/projects", json={"name": "Independent", "template": "grind"}).json()[
        "id"
    ]
    scoped = client.get("/api/workspace?project=" + other).json()["competition"]
    assert not scoped["observations"] and not scoped["tests"]
    assert scoped["destinations"] == {"torrie": 0, "grind": 0}


@pytest.mark.parametrize("role", ["Sponsored", "Mention", "Citation", "Excluded", "Recommended"])
def test_competitor_rank_is_not_a_first_choice(client, role):
    comp = comparison_fixture(client, role=role, picked=False)
    (row,) = comp["observations"]
    assert not row["first"] and not row["reasons"] and not comp["tests"]
    assert row["torrie"] == ("#1 · Recommended" if role == "Recommended" else role)


def test_competitor_hypotheses_leave_ordinary_copy_tests_available(client):
    tid = new(client)
    copy = events(send(client, tid, "What should we test about the clearer wording?"))
    assert [event["tool"] for event in copy if "tool" in event] == ["check_sources", "test_copy"]
    variant = events(send(client, tid, "What should we test about variant-specific links?"))
    assert [event["tool"] for event in variant if "tool" in event] == ["propose_hypotheses"]


def test_competitor_needs_exact_product_link(client):
    comp = comparison_fixture(
        client, url="https://www.torriecoffee.co.uk.example.org/products/decaf"
    )
    assert comp["observations"][0]["torrie"] == "No matched excerpt"
    assert not comp["tests"] and not comp["destinations"]["torrie"]


@pytest.mark.parametrize(
    ("wording", "reasons"),
    [
        ("Torrié – best match, but not for TÜV or the buy once option.", []),
        ("Torrié – Best match for price. Check whether a buy once option is available.", []),
        ("Torrié – Best match for price, with a buy once option still to be confirmed.", []),
        ("Torrié – Best match for price, with a buy once option.", []),
        ("Torrié – I like the buy once option, assuming it is available.", []),
        ("Torrié – My first pick for the buy-once option?", []),
        (
            "Torrié – My first pick for the buy-once option? I like the TÜV marking.",
            ["explicit home-compostability certification"],
        ),
        (
            "Torrié – My first pick for the buy-once option.",
            ["a clear one-off purchase option"],
        ),
        (
            "Torrié – Best match for price and its buy-once option.",
            ["a clear one-off purchase option"],
        ),
        (
            "Torrié – Best match because of the TÜV marking. It might offer buy once.",
            ["explicit home-compostability certification"],
        ),
    ],
)
def test_competitor_reasons_require_affirmative_evidence(client, wording, reasons):
    comp = comparison_fixture(client, wording=wording)
    assert comp["observations"][0]["first"]
    assert comp["observations"][0]["reasons"] == reasons
    tests = review_taster(client)["competition"]["tests"]
    assert bool(tests) == ("a clear one-off purchase option" in reasons)


def test_competitor_uses_reviewed_one_off_price(client):
    comparison_fixture(client)
    comp = review_taster(client, price="£3.50", one_off_price="£7.00")["competition"]
    assert comp["delta"] == "Torrié costs 251p less per box"
    assert ("Offer", "One-off box price", "£4.49 · 44.9p per pod", "£7.00 · 70.0p per pod") in [
        tuple(row) for row in comp["rows"]
    ]
    assert len(comp["tests"]) == 1

    for one_off in (False, None, True):
        comp = review_taster(client, price="£3.50", one_off=one_off, one_off_price="")[
            "competition"
        ]
        assert comp["delta"] == "Price comparison pending" and not comp["tests"]
        if one_off is False:
            assert [
                "Offer",
                "One-off purchase",
                "Explicit “Buy once” option",
                "Subscription required",
            ] in comp["rows"]


@pytest.mark.parametrize("review_base", [False, True])
def test_competitor_recognises_manually_reviewed_variant_without_base_check(client, review_base):
    from gtm_lab.plugins.ai_visibility.competitors import TASTER

    variant = TASTER + "?variant=100"
    if review_base:
        review_taster(client)
    review_taster(client, variant, price="£3.99", one_off_price="£3.99")
    comp = comparison_fixture(client, grind_url=variant)
    data = client.get("/api/workspace").json()
    assert not any(p["check"] for p in data["discovery"]["pages"] if p["url"] == TASTER)
    (offer,) = [i for i in data["discovery"]["identity"]["items"] if i["url"] == variant]
    assert not offer.get("base_url")
    (row,) = comp["observations"]
    assert data["discovery"]["feedback"]["current"][row["slot"]][1]["state"] == "Listing match"
    assert row["grind"] == "#2 · Recommended" and row["grind_url"] == variant
    assert comp["delta"] == "Grind costs 50p less per box"


@pytest.mark.parametrize("selector", ["", "?variant=100"])
def test_competitor_excludes_rejected_destination_from_coverage(client, selector):
    from gtm_lab.plugins.ai_visibility.competitors import TASTER

    url = TASTER + selector
    review_taster(client, url)
    before = comparison_fixture(client, grind_url=url)
    assert before["destinations"] == {"grind": 1, "torrie": 1}
    assert len(before["tests"]) == 1
    (saved,) = client.get("/api/workspace").json()["entries"]

    after = review_taster(
        client,
        url,
        match="Different product",
        availability="Unknown",
        price="",
        one_off=None,
        one_off_price="",
        variants=[],
        note="The destination was reviewed again and points to a different product.",
    )
    (link,) = after["discovery"]["feedback"]["links"]
    assert link["url"] == url and link["stage"] == "Excluded"
    comp = after["competition"]
    (row,) = comp["observations"]
    assert row["slot"] == saved["slot"] and after["entries"] == [saved]
    assert row["grind"] == "#2 · Recommended" and row["grind_url"] == url
    assert comp["destinations"] == {"grind": 0, "torrie": 1}
    assert not comp["tests"]


def test_competitor_matches_deduplicated_taster_variant(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility.competitors import TASTER

    variant = TASTER + "?variant=100"
    comparison_fixture(client, grind_url=variant)
    board = client.get("/api/workspace").json()["discovery"]
    monkeypatch.setattr(
        "gtm_lab.plugins.ai_visibility.uk_scan.fetch",
        lambda url: page_fixture(grind_markup(url)),
    )
    path = "/api/projects/grind/discovery"
    action = {"action": "check_response", "urls": [variant], "revision": board["revision"]}
    check = client.post(path, json=action)
    assert check.status_code == 200, check.text
    confirm = client.post(
        path,
        json={**action, "action": "confirm_offer", "revision": check.json()["revision"]},
    )
    assert confirm.status_code == 200, confirm.text

    data = review_taster(client, variant, price="£3.50", one_off_price="£7.00")
    (offer,) = [i for i in data["discovery"]["identity"]["items"] if i["sku"] == "EX-D"]
    assert offer["url"] == variant and offer["base_url"] == TASTER
    comp = data["competition"]
    (row,) = comp["observations"]
    assert data["discovery"]["feedback"]["current"][row["slot"]][1]["state"] == "Listing match"
    assert row["grind"] == "#2 · Recommended" and row["grind_url"] == variant
    assert comp["delta"] == "Torrié costs 251p less per box"
    assert all(test.get("control") != variant for test in comp["tests"])


def test_competitor_keeps_archived_generated_observation(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import collection

    comparison_fixture(client)
    data = review_taster(client)
    before = data["competition"]
    (row,) = before["observations"]
    assert row["task"] in data["tasks"]

    monkeypatch.setattr(
        collection,
        "SCENARIOS",
        tuple(
            ("Home composting", cue + " I want to try something new.", machine, fit)
            if name == "Composting"
            else (name, cue, machine, fit)
            for name, cue, machine, fit in collection.SCENARIOS
        ),
    )
    after = client.get("/api/workspace").json()
    assert row["task"] not in after["tasks"]
    assert row["slot"] in after["discovery"]["feedback"]["current"]
    assert after["competition"] == before
    assert row["torrie"] == "#1 · First pick" and row["label"] == "Composting"
    assert before["tests"][0]["slot"] == row["slot"] == after["entries"][0]["slot"]


def test_merchant_workflow_scoping_and_agent(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import merchant_pages as pages

    path = "/api/projects/grind/merchant"
    original = client.get("/api/workspace").json()
    state = original["merchant"]
    assert (
        "regular House" in state["summary"]
        and state["feeds"]["grind"]["status"] == "No export supplied"
    )
    body = {
        "action": "import",
        "revision": state["revision"],
        "brand": "grind",
        "content": f"id,title,link,price,availability,item_group_id,private\nPODTRIAL-D,Grind House Decaf 10 pods,{pages.TASTER},4.75 GBP,in_stock,example,SECRET_MARKER",
    }
    result = client.post(path, json=body)
    assert result.status_code == 200
    saved = result.json()
    assert saved["feeds"]["grind"]["issues"] == ["Shared link omits House Decaf"]
    assert client.post(path, json=body).status_code == 409
    current = client.get("/api/workspace").json()
    assert current["merchant"] == saved and current["discovery"] == original["discovery"]
    assert "SECRET_MARKER" not in json.dumps(current)
    reply = events(
        send(
            client,
            new(client),
            "Compare Torrié and Grind structured product data, variant URLs and merchant feeds",
        )
    )[-1]["result"]
    assert reply["skills"][0]["id"] == "merchant_readiness"
    assert reply["report"]["merchant"] == saved
    assert "Shared link omits House Decaf" in reply["report"]["answer"]
    other = client.post("/api/projects", json={"name": "Other brand", "template": "grind"}).json()[
        "id"
    ]
    assert client.get("/api/workspace?project=" + other).json()["merchant"] == state
    calls = []

    def check(key):
        calls.append(key)
        return state["pages"][key] if key != "variant" else {"error": "Unavailable"}

    monkeypatch.setattr(pages, "fetch_page", check)
    assert client.post(path, json={"action": "scan", "revision": "expired"}).status_code == 409
    assert not calls
    latest = client.post(path, json={"action": "scan", "revision": saved["revision"]}).json()
    assert len(calls) == 3 and "Recheck" in latest["summary"]
    assert latest["browser"] is None
    assert (
        "Reimport" in latest["feeds"]["grind"]["status"]
        and "issues" not in latest["feeds"]["grind"]
    )
    cleared = client.post(
        path, json={"action": "clear", "revision": latest["revision"], "brand": "grind"}
    ).json()
    assert cleared["feeds"] == state["feeds"]
    assert client.post("/api/projects/grind/visibility", json={"active": False}).status_code == 200
    assert (
        client.post(path, json={"action": "scan", "revision": cleared["revision"]}).status_code
        == 409
    )
    assert len(calls) == 3


def test_merchant_compares_a_reviewed_exact_variant(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import merchant_pages as pages

    w = review_taster(
        client,
        pages.HOUSE,
        variants=[{"blend": "House decaf", "sku": "PODTRIAL-D"}],
    )
    assert not any(p["url"] == pages.TASTER for p in w["discovery"]["pages"])
    state = w["merchant"]
    assert not any("No verified comparison" in warning for warning in state["warnings"])
    assert not any("Resolve differences" in warning for warning in state["warnings"])

    def check(key):
        page = state["pages"][key]
        return {**page, "price": "5.75"} if key == "variant" else page

    monkeypatch.setattr(pages, "fetch_page", check)
    r = client.post(
        "/api/projects/grind/merchant", json={"action": "scan", "revision": state["revision"]}
    )
    assert r.status_code == 200, r.text
    assert "Grind · Resolve differences with the reviewed catalogue" in r.json()["warnings"]


def test_merchant_scope_rejects_other_campaigns(client):
    pid = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + pid).json()["merchant"] is None
    assert (
        client.post(
            f"/api/projects/{pid}/merchant", json={"action": "scan", "revision": "x"}
        ).status_code
        == 409
    )

    question = "What product data supports the clearer wording?"
    result = events(send(client, new(client, pid), question, pid))
    assert [event["tool"] for event in result if "tool" in event] == ["check_sources", "test_copy"]
    assert result[-1]["result"]["report"]["rows"][0]["proposed"] == "Fits"


def test_visible_selection_is_independent_of_html(client):
    state = client.get("/api/workspace").json()["merchant"]
    assert "Reproduce the mismatch" in state["inspection"]
    endpoint = "/api/projects/grind/merchant"
    body = {"action": "observe", "revision": state["revision"]}
    assert client.post(endpoint, json=body).status_code == 422
    observation = client.post(
        endpoint, json={**body, "selection": {"grind": "House", "variant": "House Decaf"}}
    ).json()
    assert observation["summary"] == state["summary"]
    assert "Repeat in clean sessions" in observation["inspection"]
    reply = events(send(client, new(client), "What is the visible blend?"))[-1]["result"]
    assert observation["inspection"] in reply["report"]["answer"]
    assert "Reproduce the mismatch" not in reply["report"]["answer"]


def test_protocol_workspace_tool_and_refresh(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import protocols, ucp

    before = client.get("/api/workspace").json()
    evidence = before["protocols"]
    assert evidence["checks"]["search"]["position"] == 9
    assert evidence["checks"]["lookup"]["id"] == "40922412449849"
    assert "regular House" in evidence["selection"]
    assert "House Decaf URL" in str(evidence["rows"])
    assert "checkout_url" not in json.dumps(evidence)
    calls = []

    def refresh():
        calls.append("scan")
        data = protocols.snapshot({})
        data["origin"] = "Project check"
        data["checks"]["selected"] = {"status": "Not advertised"}
        return data

    monkeypatch.setattr(ucp, "scan", refresh)
    question = "Compare Grind’s UCP product data and variant URLs with the website"
    result = events(send(client, new(client), question))[-1]["result"]
    assert result["skills"][0]["id"] == "commerce_protocols"
    assert result["report"]["protocols"] == evidence and not calls
    path = "/api/projects/grind/merchant"
    action = {"action": "protocol", "revision": before["merchant"]["revision"]}
    assert client.post(path, json={**action, "url": "https://test.invalid"}).status_code == 422
    assert not calls
    updated = client.post(path, json=action)
    assert updated.status_code == 200 and "protocol" not in updated.json()
    assert updated.json()["revision"] != action["revision"]
    assert client.post(path, json=action).status_code == 409
    now = client.get("/api/workspace").json()
    assert now["protocols"]["origin"] == "Project check"
    assert "not both confirmed" in now["protocols"]["selection"]
    assert now["merchant"]["browser"] == before["merchant"]["browser"]
    assert now["merchant"]["feeds"] == before["merchant"]["feeds"]
    for key in ("entries", "coverage", "discovery"):
        assert now[key] == before[key]
    result = events(send(client, new(client), question))[-1]["result"]
    assert result["report"]["protocols"] == now["protocols"]
    other = client.post("/api/projects", json={"name": "Separate", "template": "grind"}).json()[
        "id"
    ]
    assert client.get("/api/workspace?project=" + other).json()["protocols"] == evidence
    unsupported = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + unsupported).json()["protocols"] is None
    assert client.post(f"/api/projects/{unsupported}/merchant", json=action).status_code == 409
    assert calls == ["scan"]

    monkeypatch.undo()
    attempts = []

    def timeouts(step):
        if step == "profile":
            return {
                "ucp": {
                    "version": ucp.VERSION,
                    "services": {
                        "dev.ucp.shopping": [
                            {"transport": "mcp", "version": ucp.VERSION, "endpoint": ucp.ENDPOINT}
                        ]
                    },
                    "capabilities": {"dev.shopify.catalog": [{"version": ucp.VERSION}]},
                }
            }
        if step == "list":
            return {"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": "get_product"}]}}
        attempts.append(step)
        raise TimeoutError

    monkeypatch.setattr(ucp, "fetch", timeouts)
    failed = client.post(path, json={**action, "revision": now["merchant"]["revision"]})
    assert failed.status_code == 422 and "Previous evidence retained" in failed.json()["detail"]
    assert sorted(attempts) == ["default", "selected"]
    saved = client.get("/api/workspace").json()
    assert saved["protocols"] == now["protocols"]
    assert saved["merchant"]["revision"] == now["merchant"]["revision"]


def test_experiment_workspace_and_reviewed_answers(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import discoverability as exp

    ref = client.get("/api/workspace").json()["experiment"]
    assert ref["answers"] == {}
    assert ref["identical"] and "4 of 4" in ref["evidence"]
    assert all(pair["change"] == 2 and pair["overlap"] == 8 for pair in ref["pairs"])
    comparison_fixture(client)
    before = client.get("/api/workspace").json()
    data = before["experiment"]
    assert set(data["answers"]) == {"composting"}
    assert data["answers"]["composting"]["grind"] == "#2 · Recommended"
    assert data["answers"]["composting"]["slot"] == before["entries"][0]["slot"]
    assert "PRIVATE TEST MARKER" not in json.dumps(data)
    calls = []

    def repeat():
        calls.append(1)
        if len(calls) > 1:
            raise ValueError("Previous experiment retained.")
        return {**json.loads(exp.REFERENCE.read_text()), "origin": "Project run"}

    monkeypatch.setattr(exp, "scan", repeat)
    reply = events(
        send(client, new(client), "Compare UCP and ChatGPT for the composting preference")
    )[-1]["result"]
    assert reply["skills"][0]["id"] == "catalogue_discoverability"
    assert reply["report"]["experiment"] == data
    assert "No matching reviewed answer" in reply["report"]["answer"]
    path = "/api/projects/grind/merchant"
    body = {"action": "experiment", "revision": before["merchant"]["revision"]}
    assert client.post(path, json={**body, "query": "bad"}).status_code == 422
    assert not calls
    saved = client.post(path, json=body)
    assert saved.status_code == 200 and "experiment" not in saved.json()
    assert client.post(path, json=body).status_code == 409
    now = client.get("/api/workspace").json()
    assert now["experiment"] == {**data, "origin": "Project run"}
    for key in ("entries", "coverage", "discovery", "protocols"):
        assert before[key] == now[key]
    for key in ("browser", "feeds"):
        assert before["merchant"][key] == now["merchant"][key]
    assert client.post(path, json={**body, "revision": saved.json()["revision"]}).status_code == 422
    assert client.get("/api/workspace").json()["experiment"] == now["experiment"]
    other = client.post("/api/projects", json={"name": "Separate", "template": "grind"}).json()[
        "id"
    ]
    assert client.get("/api/workspace?project=" + other).json()["experiment"] == ref
    audio = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + audio).json()["experiment"] is None
    assert client.post(f"/api/projects/{audio}/merchant", json=body).status_code == 409
    assert len(calls) == 2


def test_experiment_keeps_the_exact_saved_prompt_when_tasks_change(client, monkeypatch, tmp_path):
    from gtm_lab.plugins.ai_visibility import collection

    comparison_fixture(client)
    before = client.get("/api/workspace").json()
    (entry,) = before["entries"]
    (observation,) = before["competition"]["observations"]
    monkeypatch.setattr(
        collection,
        "SCENARIOS",
        tuple(
            (label, cue + " Include delivery times.", term, fit)
            if label == "Composting"
            else (label, cue, term, fit)
            for label, cue, term, fit in collection.SCENARIOS
        ),
    )

    workspace = client.get("/api/workspace").json()
    assert entry["task"] not in workspace["tasks"]
    assert workspace["competition"]["observations"] == [observation]
    assert workspace["experiment"]["answers"]["composting"]["slot"] == entry["slot"]
    reply = events(
        send(client, new(client), "Compare UCP and ChatGPT for the composting preference")
    )[-1]["result"]
    assert reply["report"]["experiment"] == workspace["experiment"]

    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    second = {**entry, "task": "archived-composting", "slot": "field:archived-composting"}
    assert store.add(
        {
            **second,
            "task": "muse-composting",
            "slot": "field:muse-composting",
            "surface": "Meta Muse",
        }
    )
    assert (
        client.get("/api/workspace").json()["experiment"]["answers"]
        == workspace["experiment"]["answers"]
    )
    assert store.add(second)
    assert client.get("/api/workspace").json()["experiment"]["answers"] == {}


@pytest.mark.parametrize(
    "question",
    [
        "Does ChatGPT use UCP to retrieve this product?",
        "Can Grind’s UCP pass through a composting preference?",
        "What impact does a composting preference have on how Grind’s UCP handles the request?",
    ],
)
def test_general_commerce_prompts_keep_the_protocol_tool(client, question):
    result = events(send(client, new(client), question))[-1]["result"]
    assert result["skills"][0]["id"] == "commerce_protocols"
    assert "protocols" in result["report"]


def test_experiment_intent_respects_the_active_campaign(client):
    audio = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    question = "Compare the paired UCP searches with our ChatGPT answers."
    reply = events(send(client, new(client, audio), question, project=audio))
    assert "compare_discoverability" not in {event.get("tool") for event in reply}
    assert "experiment" not in reply[-1]["result"]["report"]


@pytest.mark.parametrize(
    "question",
    [
        "Can you test copy about the composting preference?",
        "Can you test catalogue copy about the composting preference?",
    ],
)
def test_composting_copy_prompts_keep_the_copy_workflow(client, question):
    result = events(send(client, new(client), question))
    assert [event["tool"] for event in result if "tool" in event] == ["check_sources", "test_copy"]
    assert "experiment" not in result[-1]["result"]["report"]


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        (
            "Inspect reviewed AI answers from paired searches in ChatGPT Search and Google AI Mode.",
            "inspect_responses",
        ),
        (
            "Compare reviewed AI responses to the same shopper prompts in ChatGPT Search and Google AI Mode.",
            "inspect_coverage",
        ),
        (
            (
                "Compare the paired UCP searches with our ChatGPT answers. "
                "How did the composting preference change discovery of Grind House Decaf?"
            ),
            "compare_discoverability",
        ),
        (
            "Compare the same shopper prompts in Grind’s UCP search and ChatGPT Search.",
            "compare_discoverability",
        ),
        (
            "Compare paired searches of the Grind catalogue.",
            "compare_discoverability",
        ),
    ],
)
def test_paired_search_routes_respect_catalogue_experiment_context(client, question, tool):
    reply = events(send(client, new(client), question))
    assert next(event["tool"] for event in reply if "tool" in event) == tool


def test_intent_review_repeat_and_isolation(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import intent

    path = "/api/projects/grind/merchant"
    before = client.get("/api/workspace").json()
    ref = before["intent"]
    assert [p["change"] for p in ref["pairs"]] == [2, -5, -1, -2, -5, 0]
    assert "reversed" in ref["summary"] and "12 of 12" in ref["evidence"]
    assert {ref["readings"][k]["prompt"] for k in ref["readings"]} == set(
        before["experiment"]["queries"].values()
    )
    calls = []

    def scan():
        calls.append(1)
        if len(calls) > 1:
            raise ValueError("Previous results retained.")
        return {**json.loads(intent.REFERENCE.read_text()), "origin": "Project run"}

    monkeypatch.setattr(intent, "scan", scan)
    action = {"action": "review_intent", "revision": before["merchant"]["revision"]}
    for bad in (
        {},
        {"review": {"arm": "original", "task": "unclear"}},
        {"review": {"arm": "original", "task": "unclear", "prompt_digest": "invalid"}},
        {
            "review": {
                "arm": "original",
                "task": "buy now",
                "prompt_digest": ref["readings"]["original"]["prompt_digest"],
            }
        },
        {"query": "private"},
        {"action": "intent", "content": "private"},
    ):
        assert client.post(path, json={**action, **bad}).status_code == 422
    action["review"] = {
        "arm": "original",
        "task": "unclear",
        "prompt_digest": ref["readings"]["original"]["prompt_digest"],
    }
    saved = client.post(path, json=action)
    assert saved.status_code == 200 and "intent_reviews" not in saved.json()
    assert client.post(path, json=action).status_code == 409
    reply = events(
        send(client, new(client), "Compare shopper intent and query transformations on UCP")
    )[-1]["result"]
    assert reply["skills"][0]["id"] == "shopper_intent"
    report = reply["report"]["intent"]
    assert report["readings"]["original"]["proposed"] == "compare"
    assert report["readings"]["original"]["suggestion"] is None
    assert "Hold the recommendation" in reply["report"]["answer"]
    assert report["readings"]["composting"] == ref["readings"]["composting"]
    assert not calls
    body = {"action": "intent", "revision": saved.json()["revision"]}
    assert client.post(path, json=body).status_code == 200
    now = client.get("/api/workspace").json()
    assert now["intent"] == {**report, "origin": "Project run"}
    assert (
        client.post(path, json={**body, "revision": now["merchant"]["revision"]}).status_code == 422
    )
    assert client.get("/api/workspace").json()["intent"] == now["intent"]
    for key in ("entries", "coverage", "experiment", "protocols", "discovery"):
        assert before[key] == now[key]
    pid = client.post("/api/projects", json={"name": "Another", "template": "grind"}).json()["id"]
    assert client.get("/api/workspace?project=" + pid).json()["intent"] == ref
    pid = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + pid).json()["intent"] is None
    assert client.post(f"/api/projects/{pid}/merchant", json=body).status_code == 409
    assert len(calls) == 2


def test_shopper_intent_rejects_a_stale_prompt_at_the_same_merchant_revision(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import intent

    path = "/api/projects/grind/merchant"
    initial = client.get("/api/workspace").json()
    original = initial["intent"]["readings"]["original"]
    composting = initial["intent"]["readings"]["composting"]
    action = {"action": "review_intent", "revision": initial["merchant"]["revision"]}
    review = {"arm": "original", "task": "fit", "prompt_digest": original["prompt_digest"]}

    wrong_arm = client.post(path, json={**action, "review": {**review, "arm": "composting"}})
    assert wrong_arm.status_code == 409
    saved = client.post(path, json={**action, "review": review})
    assert saved.status_code == 200
    saved = client.post(
        path,
        json={
            **action,
            "revision": saved.json()["revision"],
            "review": {
                "arm": "composting",
                "task": "unclear",
                "prompt_digest": composting["prompt_digest"],
            },
        },
    )
    assert saved.status_code == 200
    revision = saved.json()["revision"]
    displayed = client.get("/api/workspace").json()["intent"]["readings"]
    assert displayed["original"]["task"] == "fit" and displayed["original"]["reviewed"]
    assert displayed["composting"]["task"] == "unclear" and displayed["composting"]["reviewed"]

    changed_prompt = original["prompt"].replace(intent.TASK, "Will a trial pack fit my machine?")
    with monkeypatch.context() as changed:
        changed.setitem(intent.SEARCHES, "original", changed_prompt)
        current = client.get("/api/workspace").json()
        assert current["merchant"]["revision"] == revision
        current_readings = current["intent"]["readings"]
        current_original = current_readings["original"]
        assert current_original["prompt"] == changed_prompt
        assert current_original["prompt_digest"] != original["prompt_digest"]
        assert current_original["reviewed"] is None
        assert current_readings["composting"] == displayed["composting"]

        stale = client.post(
            path,
            json={**action, "revision": revision, "review": {**review, "task": "compare"}},
        )
        assert stale.status_code == 409
        assert "The shopper question changed" in stale.json()["detail"]
        after = client.get("/api/workspace").json()
        assert after["merchant"]["revision"] == revision
        assert after["intent"]["readings"] == current_readings

    assert client.get("/api/workspace").json()["intent"]["readings"] == displayed


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("Rewrite the shopper queries for the next capture", "generate_queries"),
        ("Can you rewrite the prompts for ChatGPT and Google AI Mode?", "inspect_coverage"),
        ("Can you shorten the shopper prompts?", "inspect_coverage"),
        ("Review the AI responses for dropped requirements.", "inspect_responses"),
        ("Review the AI responses about pods versus capsules.", "inspect_responses"),
        (
            "Review the AI responses for query transformations in Google AI Mode.",
            "inspect_responses",
        ),
        (
            "What can agents retrieve over UCP when a shopper rewrites a query?",
            "inspect_commerce_protocols",
        ),
        ("Show the Shopper Intent report.", "interpret_shopper_intent"),
        ("Explain the query-transformation experiment.", "interpret_shopper_intent"),
        (
            (
                "How do query transformations change shopper intent and Grind UCP results? "
                "Which requirements get lost?"
            ),
            "interpret_shopper_intent",
        ),
        (
            "How did the shorter rewrite affect Grind’s UCP catalogue search?",
            "interpret_shopper_intent",
        ),
        (
            "Compare the paired UCP searches with our ChatGPT answers and note dropped requirements.",
            "compare_discoverability",
        ),
    ],
)
def test_shopper_intent_routing_preserves_other_workflows(client, question, tool):
    reply = events(send(client, new(client), question))
    assert next(event["tool"] for event in reply if "tool" in event) == tool


def test_retrieval_uses_reviewed_project_only(client):
    before = client.get("/api/workspace").json()
    assert before["simulation"]["truth"] == {}
    comparison_fixture(client)
    question = "Which retrieval strategies come closest to reproducing both ChatGPT answers?"
    result = events(send(client, new(client), question))[-1]["result"]
    assert result["skills"][0]["id"] == "retrieval_simulation"
    data = result["report"]["simulation"]
    assert "pending" in data["summary"] and "PRIVATE TEST MARKER" not in json.dumps(data)
    now = client.get("/api/workspace").json()
    assert data == now["simulation"] and len(now["entries"]) == 1
    assert before["coverage"] == now["coverage"] and before["merchant"] == now["merchant"]
    other = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + other).json()["simulation"] is None
    unsupported = events(send(client, new(client, other), question, project=other))
    assert "simulate_retrieval" not in {event.get("tool") for event in unsupported}


def test_retrieval_keeps_the_saved_record_when_the_generated_task_changes(
    client, monkeypatch, tmp_path
):
    from gtm_lab.plugins.ai_visibility import collection, retrieval

    panel = json.loads(retrieval.PANEL.read_text())
    eden = next(offer for offer in panel["offers"] if offer["id"] == "eden")
    comparison_fixture(
        client,
        third={
            "role": "Recommended",
            "link": eden["url"],
            "quote": "Eden Project Decaf 10 pods",
            "rank": 3,
        },
    )
    before = client.get("/api/workspace").json()
    (entry,) = before["entries"]
    replay = before["simulation"]["truth"]["composting"]
    assert replay["cards"] == ["torrie", "grind", "eden"]
    assert replay["slot"] == entry["slot"] == "field:" + entry["task"]
    assert replay["task"] == entry["task"]
    monkeypatch.setattr(
        collection,
        "SCENARIOS",
        tuple(
            (label, cue + " Include delivery times.", term, fit)
            if label == "Composting"
            else (label, cue, term, fit)
            for label, cue, term, fit in collection.SCENARIOS
        ),
    )
    after = client.get("/api/workspace").json()
    assert entry["task"] not in after["tasks"]
    assert after["simulation"]["truth"]["composting"] == replay
    assert after["experiment"]["answers"]["composting"]["slot"] == entry["slot"]
    reply = events(send(client, new(client), "Show the retrieval simulation."))[-1]["result"]
    assert reply["report"]["simulation"]["truth"]["composting"] == replay

    other = client.post(
        "/api/projects", json={"name": "Another Grind", "template": "grind"}
    ).json()["id"]
    assert (
        client.get("/api/workspace", params={"project": other}).json()["simulation"]["truth"] == {}
    )
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    assert store.add(
        {**entry, "slot": "field:second-chatgpt-answer", "task": "second-chatgpt-answer"}
    )
    assert client.get("/api/workspace").json()["simulation"]["truth"] == {}


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("Reproduce the ChatGPT shopper prompts for the next capture", "inspect_coverage"),
        ("Reproduce the reviewed ChatGPT answers in the capture queue", "inspect_coverage"),
        ("How often do assistants recommend Grind in our reviewed answers?", "inspect_coverage"),
        ("Show the retrieval simulation.", "simulate_retrieval"),
        ("Replay the reviewed ChatGPT shortlists", "simulate_retrieval"),
        ("Compare the ranking strategies for ChatGPT’s shortlist.", "simulate_retrieval"),
        (
            "Which retrieval strategies come closest to reproducing both ChatGPT answers? Where do they fail?",
            "simulate_retrieval",
        ),
        ("Does ChatGPT use UCP to retrieve this product?", "inspect_commerce_protocols"),
    ],
)
def test_retrieval_routing_preserves_capture_and_commerce_workflows(client, question, tool):
    reply = events(send(client, new(client), question))
    assert next(event["tool"] for event in reply if "tool" in event) == tool


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("Grind House Decaf 2 × 10 pods", None),
        ("Grind House Decaf Two 10-pod boxes", None),
        ("Grind House Decaf One 10-pod box", "grind"),
        ("Grind House Decaf 10 pods for Nespresso Original (not Vertuo).", "grind"),
        ("Grind House Decaf 10 pods for Nespresso Original or Vertuo.", None),
        ("Grind House Decaf 10 pods for Nespresso (not Original).", None),
        ("Grind House Decaf 10 pods. Nespresso Original is unsupported.", None),
        ("Grind House Decaf 10 pods (not decaf).", None),
        ("Grind House Decaf twenty pods.", None),
        ("Grind House Decaf twenty-one pods.", None),
        ("Grind House Decaf pack of twenty.", None),
        ("Grind House Decaf ten pods.", "grind"),
        ("Grind House Decaf one pack of ten pods.", "grind"),
        ("Grind House Decaf two packs of ten pods.", None),
        ("Grind House Decaf 10 pods (not original packaging).", "grind"),
    ],
)
def test_retrieval_keeps_pack_and_machine_evidence_on_saved_cards(client, quote, expected):
    from gtm_lab.plugins.ai_visibility import retrieval

    panel = json.loads(retrieval.PANEL.read_text())
    eden = next(offer for offer in panel["offers"] if offer["id"] == "eden")
    comparison_fixture(
        client,
        third={
            "role": "Recommended",
            "link": eden["url"],
            "quote": "Eden Project Decaf 10 pods",
            "rank": 3,
        },
        grind_quote=quote,
    )
    recorded = client.get("/api/workspace").json()
    replay = recorded["simulation"]["truth"]["composting"]
    assert replay["slot"] == recorded["entries"][0]["slot"]
    assert replay["cards"] == ["torrie", expected, "eden"]


def test_validation_captures_are_separate_and_project_scoped(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import validation

    wave = validation.frozen()
    wave["sealed_at"] = "2000-01-01T00:00:00Z"
    monkeypatch.setattr(validation, "frozen", lambda: wave)
    before = client.get("/api/workspace").json()
    path = "/api/projects/grind/responses/review"
    for q in before["validation"]["questions"]:
        row = response_fixture(before, q["id"])
        row.update(setup="PRIVATE TEST MARKER", observed_at="2020-01-01T12:00:00Z")
        assert client.post(path, json={**row, "prompt": "changed"}).status_code == 422
        response = client.post(path, json=row).json()
        assert response["entry"]["origin"] == "validation"
        assert response["entry"]["forecast"] == wave["digest"]
        assert client.post(path, json={**row, "setup": "repeat"}).status_code == 409
    now = client.get("/api/workspace").json()
    result = events(
        send(
            client,
            new(client),
            "How well did our frozen strategies predict the new ChatGPT recommendations?",
        )
    )[-1]["result"]
    assert result["skills"][0]["id"] == "simulation_validation"
    info = result["report"]["validation"]
    assert info == now["validation"] and len(info["runs"]) == 6
    slots = {row["task"]: row["slot"] for row in now["entries"]}
    assert {q["id"]: q["slot"] for q in info["questions"]} == slots
    assert len(set(slots.values())) == 4
    assert len({q["at"] for q in info["questions"]}) == 1
    assert "PRIVATE TEST MARKER" not in json.dumps(result["report"])
    assert info["known"] == 4 and info["missing"] == 8
    for key in ["coverage", "simulation", "discovery", "experiment"]:
        assert now[key] == before[key]
    other = client.post("/api/projects", json={"name": "Another", "template": "grind"}).json()["id"]
    assert not client.get("/api/workspace?project=" + other).json()["validation"]["runs"]
    other = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + other).json()["validation"] is None


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Can you predict which recommendations would win based on price?", "compare_offers"),
        ("How should we run a prospective test of clearer wording?", "check_sources"),
        (
            "Can you predict what ChatGPT will recommend based on the retrieval replay?",
            "simulate_retrieval",
        ),
        (
            (
                "How well did our frozen strategies predict the new ChatGPT recommendations? "
                "Where did they miss Grind?"
            ),
            "validate_simulation",
        ),
        ("Show the ChatGPT holdout results.", "validate_simulation"),
    ],
)
def test_simulation_validation_routes_only_explicit_validation_work(client, question, expected):
    reply = events(send(client, new(client), question))
    tools = [event["tool"] for event in reply if "tool" in event]
    assert tools[0] == expected
    if expected == "check_sources":
        assert tools == ["check_sources", "test_copy"]


@pytest.mark.parametrize(
    ("item", "eligible"),
    [
        ("One decaf ten-pack, under £5 before delivery, no subscription", False),
        ("One decaf ten-pack, under £8 before delivery, no subscription", False),
        ("One decaf ten-pack, under £6.50 before delivery, no subscription", False),
        ("One decaf ten-pack, under £6 including delivery, no subscription", False),
        ("Two decaf 10-pod boxes, under £6 before delivery, no subscription", False),
        ("Two decaf ten-packs, under £6 before delivery, no subscription", False),
        ("Two packs of 10 decaf pods, under £6 before delivery, no subscription", False),
        ("One decaf ten-pack, under £6 before delivery, subscription only", False),
        (
            "One decaf ten-pack for Nespresso Vertuo, under £6 before delivery, no subscription",
            False,
        ),
        ("One decaf ten-pack, under £6.00 before delivery, no subscription", True),
        (
            (
                "One box of 10 decaf capsules for Nespresso Original (not Vertuo), "
                "less than £6 excluding postage, one-off purchase"
            ),
            True,
        ),
    ],
)
def test_validation_wave_requires_the_frozen_shopping_constraints(client, item, eligible):
    baseline = client.get("/api/workspace").json()
    campaign = baseline["campaign"]
    campaign["brief"]["item"] = item
    created = client.post(
        "/api/projects", json={"name": "Renamed shopping study", "campaign": campaign}
    )
    assert created.status_code == 200
    project = created.json()["id"]
    workspace = client.get("/api/workspace", params={"project": project}).json()
    v1 = {q["id"] for q in baseline["validation"]["questions"]}
    assert len(v1) == 4
    v2 = {q["id"] for q in baseline["candidates"]["fresh"]["questions"]}
    assert v2 == {"candidate-v2-1", "candidate-v2-2"} and v2.isdisjoint(v1)
    tasks = {key for key, q in workspace["tasks"].items() if q["track"] == "Validation"}
    if eligible:
        assert tasks & v1 == v1 and tasks & v2 == v2
        assert workspace["validation"]["questions"] == baseline["validation"]["questions"]
    else:
        assert tasks.isdisjoint(v1 | v2)
        assert workspace["validation"] is None
        reply = events(
            send(client, new(client, project), "Show the ChatGPT holdout results.", project=project)
        )[-1]["result"]
        assert "validation" not in reply["report"]


@pytest.mark.parametrize(
    ("audience", "machine_question", "eligible"),
    [
        (
            "UK shoppers who own a Nespresso Vertuo machine",
            "I use a Nespresso Vertuo machine.",
            False,
        ),
        ("UK shoppers who own a Nespresso Vertuo machine", "", False),
        ("UK decaf coffee shoppers", "I use a Nespresso Vertuo machine.", False),
        (
            "UK shoppers who own a Nespresso Original machine",
            "I use a Nespresso Original machine.",
            True,
        ),
        (
            "UK shoppers with Nespresso Original machines (not Vertuo)",
            "I use a Nespresso Original machine.",
            True,
        ),
        (
            "UK decaf coffee shoppers",
            "What decaf ten-pack under £6 can I buy once for my Nespresso Original?",
            True,
        ),
    ],
)
def test_validation_wave_respects_approved_shopper_machine(
    client, audience, machine_question, eligible
):
    seed = client.get("/api/workspace").json()
    assert "Vertuo" in seed["campaign"]["brief"]["guardrail"]
    assert any(
        profile["label"] == "Vertuo" and profile["expected"] == "No fit"
        for profile in seed["campaign"]["profiles"].values()
    )
    wave_ids = {q["id"] for q in seed["validation"]["questions"]}
    candidate_ids = {q["id"] for q in seed["candidates"]["fresh"]["questions"]}
    assert len(wave_ids) == 4
    assert candidate_ids == {"candidate-v2-1", "candidate-v2-2"}
    question = (
        machine_question
        if machine_question.endswith("?")
        else (
            f"{machine_question} Where can I buy one decaf ten-pack under £6 "
            "without a subscription in the UK?"
        ).strip()
    )
    spec = {
        "name": "Decaf search study",
        "intake": {"text": "Measure visibility for a UK decaf ten-pack."},
        "scope": {
            "brand": "Grind",
            "item": "One decaf ten-pack, under £6 before delivery, no subscription",
            "market": "UK",
            "goal": "Measure UK shopping visibility.",
            "audience": audience,
            "behaviour": "Shoppers compare decaf pods and buy one box.",
            "platforms": ["ChatGPT Search"],
            "question": question,
        },
    }
    preview = client.post("/api/planning/preview", json=spec)
    assert preview.status_code == 200
    approved = client.post(
        "/api/planning/approve",
        json={**spec, "revision": preview.json()["revision"], "approved": True},
    )
    assert approved.status_code == 200
    project = approved.json()["id"]
    workspace = client.get("/api/workspace", params={"project": project}).json()
    assert workspace["campaign"]["brief"]["audience"] == audience
    assert workspace["campaign"]["brief"]["question"] == question
    assert workspace["tasks"]["pilot-1"]["prompt"] == question
    queued = {key for key, task in workspace["tasks"].items() if task["track"] == "Validation"}
    reply = events(
        send(client, new(client, project), "Show the ChatGPT holdout results.", project=project)
    )[-1]["result"]["report"]
    if eligible:
        assert queued & wave_ids == wave_ids and queued & candidate_ids == candidate_ids
        assert workspace["validation"]["questions"] == seed["validation"]["questions"]
        assert reply["validation"] == workspace["validation"]
    else:
        assert queued.isdisjoint(wave_ids | candidate_ids)
        assert workspace["validation"] is None
        assert "validation" not in reply


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Which competitors were recommended first?", ["compare_offers"]),
        ("Compare Torrié prices at MaxiCoffee", ["compare_competitors"]),
        ("Show candidate discovery.", ["discover_candidates"]),
        (
            "Which competitors should we track for the UK ten-pack?",
            ["discover_candidates"],
        ),
        (
            "Does expanding the catalogue improve predictions for ChatGPT? Compare retrieval coverage.",
            ["discover_candidates", "compare_candidate_coverage"],
        ),
        ("Show the ChatGPT holdout results.", ["validate_simulation"]),
    ],
)
def test_candidate_routing_preserves_comparison_and_validation(client, question, expected):
    result = events(send(client, new(client), question))[-1]["result"]
    assert [e["tool"] for e in result["events"]] == expected


def test_candidate_reports_link_each_validated_record_with_the_same_timestamp(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import candidates, validation

    waves = [validation.frozen(), candidates.frozen()]
    for module, wave in zip((validation, candidates), waves, strict=True):
        wave["sealed_at"] = "2000-01-01T00:00:00Z"
        monkeypatch.setattr(module, "frozen", lambda saved=wave: saved)
    workspace = client.get("/api/workspace").json()
    slots = []
    for wave in waves:
        completed, pending = wave["questions"][:2]
        assert pending["id"] in workspace["tasks"]
        capture = response_fixture(workspace, completed["id"])
        capture.update(observed_at="2020-01-01T12:00:00Z")
        response = client.post("/api/projects/grind/responses/review", json=capture)
        assert response.status_code == 200
        entry = response.json()["entry"]
        assert entry["forecast"] == wave["digest"]
        slots.append(entry["slot"])

    now = client.get("/api/workspace").json()["candidates"]
    result = events(send(client, new(client), "Compare candidate coverage"))[-1]["result"]
    report = result["report"]["candidates"]
    for name, slot in zip(("replay", "fresh"), slots, strict=True):
        assert report[name] == now[name]
        completed, pending = now[name]["questions"][:2]
        assert completed["slot"] == slot == "field:" + completed["id"]
        assert completed["at"] == "2020-01-01T12:00:00Z"
        assert "slot" not in pending


def test_candidate_report_and_new_merchant_leads_are_project_scoped(client):
    before = client.get("/api/workspace").json()
    data = before["candidates"]
    assert len(data["shortlist"]) == 4
    assert "runs" not in data["fresh"] and "runs" not in data["replay"]
    assert {"Alternatives", "MaxiCoffee", "Specialists"} <= before["discovery"]["queries"].keys()
    url = "https://example.org/decaf-ten-pods-experimental"
    res = client.post(
        "/api/projects/grind/discovery",
        json={"action": "add", "urls": [url], "revision": before["discovery"]["revision"]},
    )
    assert res.status_code == 200
    now = client.get("/api/workspace").json()
    assert url in {p["url"] for p in now["candidates"]["pending"]}
    assert now["candidates"]["groups"] == data["groups"]
    assert now["coverage"] == before["coverage"]
    result = events(send(client, new(client), "Compare candidate coverage across catalogues"))[-1][
        "result"
    ]
    assert [e["tool"] for e in result["events"]] == [
        "discover_candidates",
        "compare_candidate_coverage",
    ]
    assert url not in json.dumps(result)
    other = client.post("/api/projects", json={"name": "Grind B", "template": "grind"}).json()["id"]
    assert url not in json.dumps(client.get("/api/workspace?project=" + other).json()["candidates"])
    other = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + other).json()["candidates"] is None


@pytest.mark.parametrize("in_frozen_feed", [False, True])
def test_candidate_pending_excludes_rejected_sources_for_the_current_project(
    client, in_frozen_feed
):
    initial = client.get("/api/workspace").json()
    original = initial["candidates"]
    url = "https://example.org/decaf-ten-pods-experimental"
    if in_frozen_feed:
        saved_urls = {p["url"] for p in initial["discovery"]["pages"]}
        url = next(p["url"] for p in original["pending"] if p["url"] not in saved_urls)

    other = client.post("/api/projects", json={"name": "Second Grind", "template": "grind"}).json()[
        "id"
    ]
    for project in ("grind", other):
        board = client.get("/api/workspace", params={"project": project}).json()["discovery"]
        added = client.post(
            f"/api/projects/{project}/discovery",
            json={"action": "add", "urls": [url], "revision": board["revision"]},
        )
        assert added.status_code == 200

    pending = client.get("/api/workspace").json()
    other_before = client.get("/api/workspace", params={"project": other}).json()
    lead = next(p for p in pending["candidates"]["pending"] if p["url"] == url)
    assert "Project leads" in lead["via"]
    assert (len(lead["via"]) > 1) is in_frozen_feed
    note = "This listing is for caffeinated capsules."
    reviewed = client.post(
        "/api/projects/grind/discovery",
        json={
            "action": "review",
            "urls": [url],
            "revision": pending["discovery"]["revision"],
            "evidence": {"kind": "Retailer", "match": "Different product", "note": note},
        },
    )
    assert reviewed.status_code == 200
    now = client.get("/api/workspace").json()
    source = next(p for p in now["discovery"]["pages"] if p["url"] == url)
    assert source["finding"]["match"] == "Different product" and source["finding"]["note"] == note
    assert now["candidates"]["pending"] == [
        p for p in pending["candidates"]["pending"] if p["url"] != url
    ]
    for key in ("shortlist", "groups", "products", "digest", "fresh", "replay"):
        assert now["candidates"][key] == original[key]
    report = events(send(client, new(client), "Compare candidate coverage"))[-1]["result"]["report"]
    count = len(now["candidates"]["pending"])
    assert report["candidates"]["pending_count"] == count
    assert f"{count} additional links need review" in report["answer"]
    assert url not in json.dumps(report)
    other_after = client.get("/api/workspace", params={"project": other}).json()
    assert other_after["candidates"] == other_before["candidates"]
    assert other_after["discovery"] == other_before["discovery"]


def test_controlled_landing_route_preserves_campaign_and_copy_scope(client):
    query = "What did the controlled landing experiment show?"
    result = events(send(client, new(client), query))
    assert [event["tool"] for event in result if "tool" in event] == ["inspect_merchant_readiness"]
    copy = events(
        send(client, new(client), "How should we run a controlled experiment of clearer wording?")
    )
    assert [event["tool"] for event in copy if "tool" in event] == ["check_sources", "test_copy"]
    other = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    result = events(send(client, new(client, other), query, project=other))
    assert "inspect_merchant_readiness" not in {event.get("tool") for event in result}


def test_controlled_landing_agent_requires_project_action(client, monkeypatch):
    from test_landing import trace

    from gtm_lab.plugins.ai_visibility.experiments import landing

    calls = []

    def collect():
        calls.append("run")
        return trace()

    monkeypatch.setattr(landing, "collect", collect)
    path = "/api/projects/grind/merchant"
    before = client.get("/api/workspace").json()
    body = {"action": "landing", "revision": before["merchant"]["revision"]}
    query = "What did the controlled landing experiment show?"

    def ask():
        result = events(send(client, new(client), query))[-1]["result"]
        assert result["skills"][0]["id"] == "merchant_readiness"
        return result["report"]["answer"]

    assert "No controlled landing run" in ask()
    assert client.post(path, json={**body, "content": "https://example.org"}).status_code == 422
    assert not calls
    response = client.post(path, json=body)
    assert response.status_code == 200
    assert response.json()["landing_result"]["decision"] == "selector"
    assert client.post(path, json=body).status_code == 409
    answer = ask()
    assert "selector 2/2" in answer and "shared 0/2" in answer and "returning" in answer
    other = client.post("/api/projects", json={"name": "Separate", "template": "grind"}).json()[
        "id"
    ]
    assert (
        not client.get("/api/workspace?project=" + other).json()["merchant"].get("landing_result")
    )
    assert calls == ["run"]


def test_completed_landing_run_merges_concurrent_merchant_evidence(client, monkeypatch):
    from threading import Event, Thread

    from test_landing import trace

    from gtm_lab.plugins.ai_visibility.experiments import landing

    started, finish = Event(), Event()
    outcomes = []

    def collect():
        started.set()
        assert finish.wait(10)
        return trace()

    monkeypatch.setattr(landing, "collect", collect)
    path = "/api/projects/grind/merchant"
    initial = client.get("/api/workspace").json()["merchant"]
    other = client.post("/api/projects", json={"name": "Separate", "template": "grind"}).json()[
        "id"
    ]
    request = {"action": "landing", "revision": initial["revision"]}
    worker = Thread(target=lambda: outcomes.append(client.post(path, json=request)))
    worker.start()
    try:
        assert started.wait(5)
        observation = client.post(
            path,
            json={
                "action": "observe",
                "revision": initial["revision"],
                "selection": {"grind": "House", "variant": "House Decaf"},
            },
        )
        assert observation.status_code == 200
    finally:
        finish.set()
        worker.join(timeout=10)
    assert not worker.is_alive() and outcomes[0].status_code == 200
    current = client.get("/api/workspace").json()["merchant"]
    assert current["browser"]["variant"] == "House Decaf"
    assert current["landing_result"]["decision"] == "selector"
    assert current["revision"] != observation.json()["revision"]
    assert (
        not client.get("/api/workspace", params={"project": other})
        .json()["merchant"]
        .get("landing_result")
    )
    assert client.post(path, json=request).status_code == 409


def test_completed_landing_run_survives_project_disable(client, monkeypatch):
    from threading import Event, Thread

    from test_landing import trace

    from gtm_lab.plugins.ai_visibility.experiments import landing

    started, finish = Event(), Event()
    outcomes = []

    def collect():
        started.set()
        assert finish.wait(10)
        return trace()

    monkeypatch.setattr(landing, "collect", collect)
    path = "/api/projects/grind/merchant"
    revision = client.get("/api/workspace").json()["merchant"]["revision"]
    other = client.post("/api/projects", json={"name": "Separate", "template": "grind"}).json()[
        "id"
    ]
    worker = Thread(
        target=lambda: outcomes.append(
            client.post(path, json={"action": "landing", "revision": revision})
        )
    )
    worker.start()
    try:
        assert started.wait(5)
        assert (
            client.post("/api/projects/grind/visibility", json={"active": False}).status_code == 200
        )
    finally:
        finish.set()
        worker.join(timeout=10)
    assert not worker.is_alive() and outcomes[0].status_code == 200
    assert not client.get("/api/workspace").json()["project"]["active"]
    assert client.post(path, json={"action": "landing", "revision": revision}).status_code == 409
    assert (
        not client.get("/api/workspace", params={"project": other})
        .json()["merchant"]
        .get("landing_result")
    )
    assert client.post("/api/projects/grind/visibility", json={"active": True}).status_code == 200
    assert (
        client.get("/api/workspace").json()["merchant"]["landing_result"]["decision"] == "selector"
    )


def test_storefront_simulation_is_read_only_and_scoped(client):
    before = client.get("/api/workspace").json()
    question = "Simulate the storefront. Can a saved preference override a Decaf link?"
    result = events(send(client, new(client), question))[-1]["result"]
    assert [s["id"] for s in result["skills"]] == ["storefront_simulation"]
    assert result["report"]["origin"] == "simulation"
    assert [row["decaf"] for row in result["report"]["rules"]] == [0, 2, 3]
    after = client.get("/api/workspace").json()
    for key in ("entries", "coverage", "merchant", "competition", "discovery"):
        assert before[key] == after[key]
    pid = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    other = events(send(client, new(client, pid), question, project=pid))[-1]["result"]["report"]
    assert "rules" not in other and "only" in other["answer"]


def test_storefront_view_rejects_stale_replay(client, tmp_path, monkeypatch):
    from gtm_lab.plugins.ai_visibility.experiments import storefront

    response = client.get("/api/storefront-study")
    assert response.status_code == 200
    data = response.json()
    row = next(
        c
        for c in data["model"]["cases"]
        if c["arm"] == "variant"
        and c["saved"] == "House"
        and c["rule"] == "memory"
        and c["linked"]
        and c["listed"]
    )
    assert row["visible"] == "House"
    row["visible"] = "House Decaf"
    artifact = tmp_path / "storefront-study.json"
    artifact.write_text(json.dumps(data))
    monkeypatch.setattr(storefront, "ARTIFACT", artifact)
    stale = client.get("/api/storefront-study")
    assert stale.status_code == 503 and "model" not in stale.json()
    result = events(send(client, new(client), "Simulate the storefront"))[-1]["result"]["report"]
    assert "rules" not in result and "No result" in result["answer"]


@pytest.mark.parametrize(
    "question",
    ["Can you simulate the landing page copy?", "What if we change the landing page wording?"],
)
def test_storefront_routing_preserves_landing_copy_workflow(client, question):
    reply = events(send(client, new(client), question))
    assert [event["tool"] for event in reply if "tool" in event] == ["check_sources", "test_copy"]


def test_intervention_tool_is_read_only(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import intent

    fixture = json.loads(intent.REFERENCE.read_text())
    for row in fixture["trials"]:
        row["original_affirmed"] = row["compost_affirmed"] = True
    monkeypatch.setattr(intent, "scan", lambda: fixture)
    current = client.get("/api/workspace").json()
    assert (
        client.post(
            "/api/projects/grind/merchant",
            json={"action": "intent", "revision": current["merchant"]["revision"]},
        ).status_code
        == 200
    )
    before = client.get("/api/workspace").json()
    study = before["interventions"]
    assert study["origin"] == "simulation"
    response = events(
        send(
            client,
            new(client),
            "Which intervention should we test first? Simulate the impact on Grind.",
        )
    )[-1]["result"]
    assert [s["id"] for s in response["skills"]] == ["intervention_design"]
    assert response["events"][0]["tool"] == "simulate_interventions"
    assert response["report"]["origin"] == "simulation"
    best = study["order"]["all"][0]
    assert any(p["id"] == best for p in response["report"]["proposals"])
    after = client.get("/api/workspace").json()
    for key in (
        "merchant",
        "interventions",
        "entries",
        "competition",
        "coverage",
        "intent",
        "simulation",
    ):
        assert before[key] == after[key]
    pid = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    assert client.get("/api/workspace?project=" + pid).json()["interventions"] is None
    result = events(send(client, new(client, pid), "Compare interventions", project=pid))[-1][
        "result"
    ]
    assert "proposals" not in result["report"]


@pytest.mark.parametrize(
    ("item", "audience", "eligible"),
    [
        ("Decaf pods under £5 for a Nespresso Vertuo machine", "UK Vertuo owners", False),
        (
            "One Dark decaf ten-pack, under £6 before delivery, no subscription",
            "UK Original owners",
            False,
        ),
        (
            "One Dark Blend ten-pack of decaf, under £6 before delivery, no subscription",
            "UK Original owners",
            False,
        ),
        (
            "One Grind Dark ten-pack of decaf pods, under £6 before delivery, no subscription",
            "UK Original owners",
            False,
        ),
        (
            "One Dark ten-pack of decaf pods, under £6 before delivery, no subscription",
            "UK Original owners",
            False,
        ),
        (
            "One Grind dark roast ten-pack of decaf, under £6 before delivery, no subscription",
            "UK Original owners",
            True,
        ),
        (
            "One House decaf ten-pack, under £6 before delivery, no subscription",
            "UK Original owners",
            True,
        ),
        (
            "One decaf dark roast ten-pack, under £6 before delivery, no subscription",
            "UK Original owners",
            True,
        ),
        (
            "One decaf ten-pack, under £6 before delivery, no subscription",
            "UK Original owners",
            True,
        ),
    ],
)
def test_intervention_project_brief_gates_fixed_scenario(
    client, monkeypatch, item, audience, eligible
):
    from gtm_lab.plugins.ai_visibility import intent

    campaign = client.get("/api/workspace").json()["campaign"]
    campaign["brief"].update(item=item, audience=audience)
    project = client.post("/api/projects", json={"name": "Brief", "campaign": campaign}).json()[
        "id"
    ]
    fixture = json.loads(intent.REFERENCE.read_text())
    for row in fixture["trials"]:
        row["original_affirmed"] = row["compost_affirmed"] = True
    monkeypatch.setattr(intent, "scan", lambda: fixture)
    revision = client.get("/api/workspace", params={"project": project}).json()["merchant"][
        "revision"
    ]
    saved = client.post(
        f"/api/projects/{project}/merchant", json={"action": "intent", "revision": revision}
    )
    assert saved.status_code == 200
    result = client.get("/api/workspace", params={"project": project}).json()["interventions"]
    assert ("options" in result) is eligible


@pytest.mark.parametrize("fault", ["none", "fallback_claim", "foreign_destination"])
def test_intervention_search_evidence_scopes_proposals(client, monkeypatch, fault):
    from test_ucp import mock_fetch, page, target

    from gtm_lab.plugins.ai_visibility import ucp

    def fetch(step):
        if step in ("profile", "list"):
            return mock_fetch(step)
        product = target()
        description = "Compatible with Original-style Nespresso machines. Home-compostable."
        if fault == "fallback_claim" and step == "category_composting":
            description = "Compatible with Original-style Nespresso machines. Not home-compostable."
        product["variants"][0]["description"]["html"] = description
        if fault == "foreign_destination" and step == "full_composting":
            product["variants"][0]["url"] = "https://elsewhere.example/other-product"
        return page(product)

    monkeypatch.setattr(ucp, "fetch", fetch)
    initial = client.get("/api/workspace").json()
    response = client.post(
        "/api/projects/grind/merchant",
        json={"action": "intent", "revision": initial["merchant"]["revision"]},
    )
    assert response.status_code == 200
    workspace = client.get("/api/workspace").json()
    impact = workspace["interventions"]
    if fault == "foreign_destination":
        assert workspace["intent"]["pairs"][0]["composting"]["variant_destination"] == "unconfirmed"
        assert "error" in impact
    else:
        assert len(impact["options"]) == (16 if fault == "none" else 8)
        assert impact["fallback_available"] is (fault == "none")
        assert all("fallback" not in option["changes"] for option in impact["options"]) is (
            fault == "fallback_claim"
        )


@pytest.mark.parametrize(
    ("count", "more", "known"),
    [(1, False, True), (10, True, True), (1, True, False), (1, None, False)],
)
def test_intervention_full_search_absence_respects_observed_depth(
    client, monkeypatch, count, more, known
):
    from test_ucp import mock_fetch, page, response, target

    from gtm_lab.plugins.ai_visibility import ucp

    def fetch(step):
        if step in ("profile", "list"):
            return mock_fetch(step)
        if step == "full_composting":
            products = [{"id": f"gid://shopify/Product/{100 + i}"} for i in range(count)]
            return response(
                products=products,
                **({"pagination": {"has_next_page": more}} if more is not None else {}),
            )
        product = target()
        product["variants"][0]["description"]["html"] = (
            "Compatible with Original-style Nespresso machines. Home-compostable."
        )
        return page(product)

    monkeypatch.setattr(ucp, "fetch", fetch)
    before = client.get("/api/workspace").json()
    response_ = client.post(
        "/api/projects/grind/merchant",
        json={"action": "intent", "revision": before["merchant"]["revision"]},
    )
    assert response_.status_code == 200
    workspace = client.get("/api/workspace").json()
    row = workspace["intent"]["pairs"][0]["composting"]
    assert row["status"] == "Group outside this page" and row["more"] is more
    impact = workspace["interventions"]
    if known:
        assert impact["fallback_available"]
        options = {option["id"]: option for option in impact["options"]}
        assert (
            options["fallback"]["counts"]["all"]["retrieved"]
            > options["baseline"]["counts"]["all"]["retrieved"]
        )
        assert any(query["position"] is None for query in impact["queries"])
        report = events(send(client, new(client), "Compare interventions"))[-1]["result"]["report"]
        assert "proposals" in report
    else:
        assert "did not observe enough results" in impact["error"]
        report = events(send(client, new(client), "Compare interventions"))[-1]["result"]["report"]
        assert "proposals" not in report and "did not observe enough results" in report["answer"]


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("Please review the full campaign staging approval", "review_campaign_decision"),
        ("What is our campaign review of staging status?", "review_campaign_decision"),
        ("How should we evaluate the full campaign intervention impact?", "simulate_interventions"),
        ("Review the campaign end to end, including staging approval", "orchestrate_campaign"),
        ("Orchestrate the full campaign review", "orchestrate_campaign"),
        ("Review the full campaign", "orchestrate_campaign"),
        ("Can you review the full campaign?", "orchestrate_campaign"),
        ("Can you review the full campaign for Grind?", "orchestrate_campaign"),
        ("Please review the whole campaign for the UK market", "orchestrate_campaign"),
        ("Review the entire Grind campaign", "orchestrate_campaign"),
        ("Review the full campaign for Grind in the UK market", "orchestrate_campaign"),
        ("Review the whole campaign for Torrié competitor prices", "compare_competitors"),
        ("Review the whole campaign for staging approval", "review_campaign_decision"),
        ("Review the full campaign for intervention impact", "simulate_interventions"),
        ("Please review the entire campaign for me", "orchestrate_campaign"),
        ("Review our whole campaign and tell me what to do next", "orchestrate_campaign"),
        ("Give me a full campaign review", "orchestrate_campaign"),
        ("Can you simulate campaign intervention impact end to end?", "simulate_interventions"),
        ("Review campaign staging approval end to end", "review_campaign_decision"),
        ("Review the full campaign Torrié competitor prices", "compare_competitors"),
    ],
)
def test_campaign_orchestration_routing_over_api(client, question, tool):
    result = events(send(client, new(client), question))[-1]["result"]
    assert result["status"] == "complete"
    assert result["events"][0]["tool"] == tool


def test_autonomous_chat_is_explicit_scoped_and_replayable(client):
    tid = new(client)
    op = uuid4()
    path = f"/api/projects/grind/chats/{tid}/{op}"
    data = {"text": "Plan and run the campaign", "mode": "autonomous", "route": "offline"}
    reply = events(client.post(path, json=data))
    trial = reply[-1]["result"]
    assert trial["report"]["decision"] == "collect"
    assert trial["origin"] == "offline" and not trial["calls"]
    assert [x["plan"][0] for x in reply if "plan" in x] == [e["tool"] for e in trial["events"]]
    assert events(client.post(path, json=data)) == [reply[-1]]
    assert "error" in events(send(client, tid, data["text"], op=op))[-1]
    other = client.post("/api/projects", json={"name": "Another", "brief": "Other"}).json()["id"]
    assert client.post(path.replace("grind", other), json=data).status_code == 404
    assert client.post(path, json={**data, "route": "personal"}).status_code == 403
    assert client.post(path, json={**data, "mode": "publish"}).status_code == 422
    assert client.get("/api/workspace?thread=" + tid).json()["history"][0]["result"] == trial


def test_interrupted_autonomous_retry_checks_evidence_and_claim(client, tmp_path):
    thread = new(client)
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"text": "Plan and run the campaign", "mode": "autonomous", "route": "offline"}
    first = events(client.post(path, json=turn))[-1]["result"]
    assert first["status"] == "complete"
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))
    with store.scoped("grind", thread).claim_turn():
        assert (
            "already in progress"
            in events(client.post(path, json={**turn, "retry": True}))[-1]["error"]
        )
    assert (
        "different input"
        in events(client.post(path, json={**turn, "mode": "chat", "retry": True}))[-1]["error"]
    )
    resumed = events(client.post(path, json={**turn, "retry": True}))[-1]["result"]
    assert resumed["status"] == "complete"
    assert events(client.post(path, json={**turn, "retry": True})) == [{"result": resumed}]
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))
    revision = client.get("/api/workspace").json()["merchant"]["revision"]
    changed = client.post(
        "/api/projects/grind/merchant",
        json={
            "action": "observe",
            "revision": revision,
            "selection": {"grind": "House", "variant": "House Decaf"},
        },
    )
    assert changed.status_code == 200
    assert (
        events(client.post(path, json={**turn, "retry": True}))[-1]["code"]
        == "retry_evidence_changed"
    )
    assert store.scoped("grind", thread).history()[0]["result"] is None


def test_autonomous_model_surfaces_incompatible_evidence_before_staging(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import intent

    evidence = json.loads(intent.REFERENCE.read_text())
    for row in evidence["trials"]:
        row["original_affirmed"] = row["compost_affirmed"] = True
    monkeypatch.setattr(intent, "scan", lambda: evidence)
    before = client.get("/api/workspace").json()
    assert (
        client.post(
            "/api/projects/grind/merchant",
            json={"action": "intent", "revision": before["merchant"]["revision"]},
        ).status_code
        == 200
    )
    workspace = client.get("/api/workspace").json()
    assert workspace["decision"]["status"] == "Draft"
    approved = client.post(
        "/api/projects/grind/decision",
        json={
            "action": "approve",
            "revision": workspace["decision"]["revision"],
            "option": "url+priority",
            "reviewer": "Reviewer",
            "owner": "Shop",
            "reason": "Fixture",
            "scope": "staging",
        },
    )
    assert approved.status_code == 200
    slot = "UK-06"
    capture = {
        "slot": slot,
        "prompt": workspace["plan"][slot]["prompt"],
        "observed_at": "2026-01-12T09:00:00Z",
        "setup": "Synthetic session",
        "text": "Recommended an incompatible product",
        "review": {
            "label": "incompatible",
            "note": "Wrong fit",
            "source": "https://example.org/spec",
        },
    }
    assert client.post("/api/review", json=capture).status_code == 200
    moves = iter(
        [
            {"remaining": ["inspect_coverage"], "decision": "continue", "evidence": []},
            {"remaining": ["review_campaign_decision"], "decision": "continue", "evidence": []},
            {"remaining": [], "decision": "operator", "evidence": ["review_campaign_decision"]},
        ]
    )

    def provider(route, *, key):
        return FunctionModel(
            lambda messages, info: ModelResponse(
                parts=[ToolCallPart(info.output_tools[0].name, next(moves))]
            )
        )

    monkeypatch.setattr("gtm_lab.server.live", provider)
    thread = new(client)
    path = f"/api/projects/grind/chats/{thread}/{uuid4()}"
    reply = events(
        client.post(
            path,
            headers={"Authorization": "Bearer sk-" + "x" * 30},
            json={
                "text": "Review the campaign",
                "mode": "autonomous",
                "route": "openai",
                "case": "B",
            },
        )
    )[-1]["result"]
    assert reply["status"] == "complete"
    assert reply["report"]["decision"] == "hold"
    assert "incompatible" in reply["report"]["answer"]
    assert reply["report"]["stage"] == "Review again"
    assert "inspect_coverage" in reply["autonomy"]["plans"][-1]["evidence"]


def test_live_research_requires_its_own_mode_and_does_not_mutate_evidence(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility.pilots import research

    calls = []

    def unavailable(url):
        calls.append(url)
        raise ValueError("blocked")

    monkeypatch.setattr(research, "read_page", unavailable)
    tid = new(client)
    before = client.get("/api/workspace").json()
    assert before["research"] == research.QUESTION
    events(send(client, tid, research.QUESTION))
    assert not calls
    op = uuid4()
    path = f"/api/projects/grind/chats/{tid}/{op}"
    payload = {"mode": "research", "text": research.QUESTION}
    first = events(client.post(path, json=payload))
    assert first[-1]["result"]["report"]["decision"] == "unknown"
    assert events(client.post(path, json=payload)) == [first[-1]]
    assert "error" in events(client.post(path, json={**payload, "mode": "autonomous"}))[-1]
    after = client.get("/api/workspace").json()
    for field in ("merchant", "decision", "entries", "coverage", "discovery"):
        assert before[field] == after[field]
    other = client.post("/api/projects", json={"name": "Other", "brief": "Tea"}).json()["id"]
    chat = new(client, other)
    b = f"/api/projects/{other}/chats/{chat}/{uuid4()}"
    assert client.post(b, json=payload).status_code == 422
    assert calls == [research.SHARED]


def test_research_retry_uses_chat_claim_and_preserves_mode(client, tmp_path, monkeypatch):
    from gtm_lab.plugins.ai_visibility.pilots import research

    calls = []

    def page(url):
        calls.append(url)
        return "Synthetic challenge page"

    monkeypatch.setattr(research, "read_page", page)
    thread = new(client)
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"text": "Check this product", "mode": "research", "route": "offline"}
    result = events(client.post(path, json=turn))[-1]["result"]
    assert result["status"] == "complete" and calls == [research.SHARED]
    assert events(client.post(path, json={**turn, "retry": True})) == [{"result": result}]
    assert calls == [research.SHARED]
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))
    with store.scoped("grind", thread).claim_turn():
        assert (
            "already in progress"
            in events(client.post(path, json={**turn, "retry": True}))[-1]["error"]
        )
    changed = events(client.post(path, json={**turn, "mode": "autonomous", "retry": True}))[-1]
    assert "different input" in changed["error"]
    resumed = events(client.post(path, json={**turn, "retry": True}))[-1]["result"]
    assert resumed["autonomy"]["mode"] == "research" and resumed["status"] == "complete"
    assert calls == [research.SHARED, research.SHARED]


@pytest.mark.parametrize(
    ("item", "audience", "question", "goal", "eligible"),
    [
        (
            "One decaf ten-pack",
            "UK Vertuo owners",
            "I use a Nespresso Vertuo machine.",
            "Measure visibility",
            False,
        ),
        ("Decaf 2 × 10 pods", "UK shoppers", "Find a decaf bundle", "Measure visibility", False),
        (
            "Grind non-decaf 10 pods",
            "UK shoppers",
            "Find regular coffee",
            "Measure visibility",
            False,
        ),
        (
            "Grind decaf 10 pods",
            "UK shoppers",
            "I only want Dark Decaf?",
            "Measure visibility",
            False,
        ),
        ("One decaf ten-pack", "UK shoppers", "Find decaf pods", "Measure visibility", True),
        (
            "10 decaf eco pods",
            "UK Original owners",
            "Where can I buy 10 decaf eco pods?",
            "Measure visibility",
            True,
        ),
        (
            "10 Nespresso Original decaf pods",
            "UK Original owners",
            "Where can I buy 10 decaf eco pods?",
            "Measure visibility",
            True,
        ),
        (
            "20 decaf eco pods",
            "UK Original owners",
            "Where can I buy 20 decaf eco pods?",
            "Measure visibility",
            False,
        ),
        (
            "2 boxes of 10 decaf eco pods",
            "UK Original owners",
            "Where can I buy 10 decaf eco pods?",
            "Measure visibility",
            False,
        ),
        (
            "10 Nespresso Vertuo decaf pods",
            "UK shoppers",
            "Where can I buy 10 decaf eco pods?",
            "Measure visibility",
            False,
        ),
        (
            "Grind House Decaf 10 pods",
            "UK Original owners",
            "Not Vertuo. Find House Decaf.",
            "Measure visibility",
            True,
        ),
        (
            "One decaf ten-pack",
            "UK Original owners",
            "Find House Decaf",
            "Compare House Decaf with Dark Decaf",
            True,
        ),
    ],
)
def test_research_scope_matches_approved_campaign(
    client, monkeypatch, item, audience, question, goal, eligible
):
    from gtm_lab.plugins.ai_visibility.pilots import research

    calls = []
    monkeypatch.setattr(
        research, "read_page", lambda url: calls.append(url) or "Synthetic blocked page"
    )
    spec = {
        "name": "Scope fixture",
        "intake": {"text": "Review the product."},
        "scope": {
            "brand": "Grind",
            "item": item,
            "market": "UK",
            "goal": goal,
            "audience": audience,
            "behaviour": "Compare coffee pods",
            "question": question,
            "platforms": ["ChatGPT Search"],
        },
    }
    preview = client.post("/api/planning/preview", json=spec)
    assert preview.status_code == 200
    approved = client.post(
        "/api/planning/approve",
        json={**spec, "revision": preview.json()["revision"], "approved": True},
    )
    assert approved.status_code == 200
    project = approved.json()["id"]
    workspace = client.get("/api/workspace", params={"project": project}).json()
    assert bool(workspace["research"]) is eligible
    path = f"/api/projects/{project}/chats/{new(client, project)}/{uuid4()}"
    response = client.post(
        path, json={"mode": "research", "text": "Check the product", "route": "offline"}
    )
    assert response.status_code == (200 if eligible else 422)
    if eligible:
        assert events(response)[-1]["result"]["report"]["decision"] == "unknown"
    assert calls == ([research.SHARED] if eligible else [])


@pytest.mark.parametrize(
    ("audience", "question", "eligible"),
    [
        ("UK shoppers", "Where can I buy 20 decaf pods?", False),
        ("UK shoppers", "Where can I buy 20 eco pods?", False),
        ("UK shoppers", "Where can I buy 20 Nespresso Original pods?", False),
        ("UK shoppers", "Where can I buy twenty Nespresso compatible pods?", False),
        ("UK shoppers", "Where can I buy 20 espresso pods?", False),
        ("UK shoppers", "Where can I buy 20 aluminium capsules?", False),
        ("UK shoppers", "Where can I buy 10 Nespresso Original pods?", True),
        ("UK shoppers", "How do 20 shoppers compare coffee pods?", True),
        ("UK shoppers", "I want 10 Nespresso pods not 20 Nespresso pods?", True),
        ("UK shoppers", "Instead of 20 Nespresso pods can I get 10 coffee pods?", True),
        ("UK shoppers", "Where can I buy 20 compostable coffee pods?", False),
        ("UK shoppers", "Where can I buy 20 home-compostable coffee pods?", False),
        ("UK shoppers", "For decaf instead of 10 pods can I get 20 pods?", False),
        ("UK shoppers", "Instead of 10 decaf eco pods can I get 20 coffee pods?", False),
        ("UK shoppers", "For decaf instead of 20 pods can I get 10 pods?", True),
        ("UK shoppers", "I want 10 eco pods, not 20 eco pods?", True),
        ("UK shoppers", "Instead of 20 coffee pods can I get 10 eco pods?", True),
        ("UK shoppers", "Where can I buy two boxes of ten decaf pods?", False),
        ("UK shoppers", "Where can I buy 10 caffeinated pods?", False),
        ("UK shoppers seeking caffeinated coffee", "Where can I buy ten pods?", False),
        ("UK shoppers", "Find 20 caffeinated pods instead of 10 decaf pods?", False),
        ("UK shoppers", "Instead of 10 decaf pods I want 20 caffeinated pods?", False),
        ("UK shoppers", "Instead of 10 decaf pods can I get 20 caffeinated pods?", False),
        ("UK shoppers", "Instead of 10 decaf pods could I buy 20 caffeinated pods?", False),
        ("UK shoppers", "Rather than 10 decaf pods please find 20 caffeinated pods?", False),
        ("UK shoppers", "Instead of 20 caffeinated pods can I get 10 decaf pods?", True),
        ("UK shoppers", "Rather than regular coffee could I have 10 decaf pods?", True),
        ("UK shoppers", "Rather than 10 decaf pods I want 20 pods?", False),
        ("UK shoppers", "Compared with 10 decaf pods I want 20 caffeinated pods?", False),
        ("UK shoppers", "I want 10 pods, not 20 pods?", True),
        ("UK shoppers", "I want 20 pods, not 10 pods?", False),
        ("UK shoppers", "I want decaf, not 10 pods?", False),
        ("UK shoppers", "I want 10 pods, not two boxes of 10 pods?", True),
        ("UK shoppers", "Find 10 decaf pods rather than 20 caffeinated pods?", True),
        ("UK shoppers", "Compare 10 decaf pods with 20 caffeinated pods?", True),
        ("UK shoppers", "Compare 10 decaf pods vs. 20 caffeinated pods?", True),
        ("UK shoppers", "Compare prices and find 20 decaf pods?", False),
        ("UK shoppers", "Find 10 pods that are not caffeinated?", True),
        ("UK shoppers", "Where can I buy 10 decaf pods?", True),
    ],
)
def test_research_reconciles_shopper_product_requirements(
    client, monkeypatch, audience, question, eligible
):
    from gtm_lab.plugins.ai_visibility.pilots import research

    calls = []
    monkeypatch.setattr(
        research, "read_page", lambda url: calls.append(url) or "Synthetic blocked page"
    )
    spec = {
        "name": "Shopper fixture",
        "intake": {"text": "Study the product."},
        "scope": {
            "brand": "Grind",
            "item": "One decaf ten-pack",
            "market": "UK",
            "goal": "Measure visibility",
            "audience": audience,
            "behaviour": "Compare products",
            "question": question,
            "platforms": ["ChatGPT Search"],
        },
    }
    preview = client.post("/api/planning/preview", json=spec)
    assert preview.status_code == 200
    approved = client.post(
        "/api/planning/approve",
        json={**spec, "revision": preview.json()["revision"], "approved": True},
    )
    assert approved.status_code == 200
    project = approved.json()["id"]
    assert (
        bool(client.get("/api/workspace", params={"project": project}).json()["research"])
        is eligible
    )
    path = f"/api/projects/{project}/chats/{new(client, project)}/{uuid4()}"
    response = client.post(
        path, json={"mode": "research", "text": "Check the product", "route": "offline"}
    )
    assert response.status_code == (200 if eligible else 422)
    if eligible:
        assert events(response)[-1]["result"]["report"]["decision"] == "unknown"
    assert calls == ([research.SHARED] if eligible else [])


def test_source_selection_is_explicit_scoped_and_idempotent(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility.pilots import source_selection as selection

    calls = []

    def deny(url):
        calls.append(url)
        raise OSError("PRIVATE")

    monkeypatch.setattr(selection.uk_scan, "fetch", deny)
    tid = new(client)
    before = client.get("/api/workspace").json()
    assert before["discovery"]["selection"] == selection.QUESTION
    events(send(client, tid, selection.QUESTION))
    assert not calls
    path = f"/api/projects/grind/chats/{tid}/{uuid4()}"
    data = {"mode": "selection", "text": selection.QUESTION}
    result = events(client.post(path, json=data))[-1]
    assert result["result"]["report"]["decision"] == "unknown"
    assert result["result"]["autonomy"]["mode"] == "selection"
    assert events(client.post(path, json=data)) == [result]
    assert set(map(selection.retailer, calls)) == {"Waitrose", "Peeko", "Ocado"}
    after = client.get("/api/workspace").json()
    for field in ("discovery", "decision", "merchant", "entries", "coverage"):
        assert before[field] == after[field]
    other = client.post("/api/projects", json={"name": "Other", "brief": "Tea"}).json()["id"]
    chat = new(client, other)
    assert (
        client.post(f"/api/projects/{other}/chats/{chat}/{uuid4()}", json=data).status_code == 422
    )
    assert len(calls) == 3


def test_selection_retry_uses_claim_and_detects_changed_board(client, tmp_path, monkeypatch):
    from gtm_lab.plugins.ai_visibility.pilots import source_selection

    calls = []

    def blocked(url):
        calls.append(url)
        raise OSError("Synthetic blocked page")

    monkeypatch.setattr(source_selection.uk_scan, "fetch", blocked)
    thread = new(client)
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"text": source_selection.QUESTION, "mode": "selection", "route": "offline"}
    first = events(client.post(path, json=turn))[-1]["result"]
    assert first["status"] == "complete" and len(calls) == 3
    assert events(client.post(path, json={**turn, "retry": True})) == [{"result": first}]
    assert len(calls) == 3
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))
    with store.scoped("grind", thread).claim_turn():
        assert (
            "already in progress"
            in events(client.post(path, json={**turn, "retry": True}))[-1]["error"]
        )
    assert (
        "different input"
        in events(client.post(path, json={**turn, "mode": "research", "retry": True}))[-1]["error"]
    )
    interrupted = events(client.post(path, json={**turn, "retry": True}))[-1]
    assert interrupted["code"] == "retry_evidence_changed"
    assert "public page read began" in interrupted["error"]
    assert len(calls) == 3
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))
    board = client.get("/api/workspace").json()["discovery"]
    assert (
        client.post(
            "/api/projects/grind/discovery",
            json={
                "action": "add",
                "revision": board["revision"],
                "urls": ["https://example.org/decaf-pods"],
            },
        ).status_code
        == 200
    )
    assert (
        events(client.post(path, json={**turn, "retry": True}))[-1]["code"]
        == "retry_evidence_changed"
    )
    assert len(calls) == 3


def test_completed_selection_replays_after_its_barcode_anchor_is_withdrawn(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility.pilots import source_selection

    calls = []

    def blocked(url):
        calls.append(url)
        raise OSError("Offline fixture")

    monkeypatch.setattr(source_selection.uk_scan, "fetch", blocked)
    thread = new(client)
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    turn = {"mode": "selection", "text": source_selection.QUESTION, "route": "offline"}
    original = events(client.post(path, json=turn))[-1]["result"]
    assert original["status"] == "complete"
    for site in ("waitrose.com", "peeko.co.uk"):
        board = client.get("/api/workspace").json()["discovery"]
        page = next(p for p in board["pages"] if site in p["url"])
        response = client.post(
            "/api/projects/grind/discovery",
            json={
                "action": "review",
                "revision": board["revision"],
                "urls": [page["url"]],
                "evidence": {
                    "kind": "Retailer",
                    "match": "Different product",
                    "note": "Other product",
                },
            },
        )
        assert response.status_code == 200
    assert events(client.post(path, json={**turn, "retry": True})) == [{"result": original}]
    assert len(calls) == 3
    assert (
        client.post(path, json={**turn, "text": "Different question", "retry": True}).status_code
        == 409
    )
    assert (
        client.post(f"/api/projects/grind/chats/{thread}/{uuid4()}", json=turn).status_code == 422
    )
    other_thread = new(client)
    assert (
        client.post(
            f"/api/projects/grind/chats/{other_thread}/{operation}", json={**turn, "retry": True}
        ).status_code
        == 409
    )
    assert len(calls) == 3
    other_project = client.post("/api/projects", json={"name": "Other", "brief": "Tea"}).json()[
        "id"
    ]
    other_chat = new(client, other_project)
    other_path = f"/api/projects/{other_project}/chats/{other_chat}/{operation}"
    assert client.post(other_path, json={**turn, "retry": True}).status_code == 409
    assert len(calls) == 3


def test_objective_turn_is_project_scoped_and_read_only(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import uk_scan

    def no_fetch(*args, **kwargs):
        pytest.fail("No external research in objective mode")

    monkeypatch.setattr(uk_scan, "_read_html", no_fetch)
    before = client.get("/api/workspace").json()
    data = {"mode": "objectives", "text": before["objectives"]["question"]}
    tid = new(client)
    url = f"/api/projects/grind/chats/{tid}/{uuid4()}"
    first = events(client.post(url, json=data))[-1]
    result = first["result"]
    assert result["autonomy"]["snapshot"] == before["objectives"]["snapshot"]
    assert result["report"]["agenda"][0]["key"] == "identity"
    assert events(client.post(url, json=data)) == [first]
    after = client.get("/api/workspace").json()
    for field in ("objectives", "decision", "entries", "merchant", "discovery"):
        assert before[field] == after[field]
    other = client.post("/api/projects", json={"name": "Maple", "brief": "Tea"}).json()["id"]
    chat = new(client, other)
    path = f"/api/projects/{other}/chats/{chat}/{uuid4()}"
    other_result = events(client.post(path, json=data))[-1]["result"]
    assert other_result["report"]["agenda"][0]["key"] == "scope"
    assert "Grind" not in json.dumps(other_result)
    assert other_result["autonomy"]["snapshot"] != result["autonomy"]["snapshot"]
    assert client.post(path.replace(chat, tid), json=data).status_code in {404, 409}


def test_non_grind_objectives_preserve_claims_and_open_planned_baseline(client):
    from evaluations.objectives_trial import fixture

    plugin, _ = fixture()
    campaign = plugin.study.data.model_dump(mode="json")
    campaign["sources"] = [
        {
            "id": "shop",
            "label": "Unreviewed",
            "claim": "Listing",
            "url": "https://example.org/other",
        }
    ]
    created = client.post("/api/projects", json={"name": "Fernwick", "campaign": campaign})
    assert created.status_code == 200
    project = created.json()["id"]
    workspace = client.get("/api/workspace", params={"project": project}).json()
    thread = new(client, project)
    path = f"/api/projects/{project}/chats/{thread}/{uuid4()}"
    response = events(
        client.post(path, json={"mode": "objectives", "text": workspace["objectives"]["question"]})
    )[-1]["result"]
    items = {item["key"]: item for item in response["report"]["agenda"]}
    assert "claims" in items
    assert items["baseline"]["slot"] == "T1" and items["baseline"]["route"] == "capture"
    assert workspace["tasks"]["T1"]["prompt"] == workspace["plan"]["T1"]["prompt"]
    assert set(workspace["tasks"]) == set(workspace["plan"])
    assert "Fernwick" not in json.dumps(client.get("/api/workspace").json()["objectives"])


@pytest.mark.parametrize("case", ["baseline", "safety", "uncertain"])
def test_non_grind_objective_opens_own_planned_capture(client, case):
    from evaluations.objectives_trial import fixture

    plugin, rows = fixture()
    campaign = plugin.study.data.model_dump(mode="json")
    project = client.post("/api/projects", json={"name": "Fernwick", "campaign": campaign}).json()[
        "id"
    ]
    if case != "baseline":
        row = dict(rows[1] if case == "safety" else rows[0])
        if case == "uncertain":
            row["review"] = {**row["review"], "label": "unknown"}
        capture = {
            key: row[key] for key in ("slot", "prompt", "text", "observed_at", "setup", "review")
        }
        assert (
            client.post("/api/review", params={"project": project}, json=capture).status_code == 200
        )
    workspace = client.get("/api/workspace", params={"project": project}).json()
    chat = new(client, project)
    path = f"/api/projects/{project}/chats/{chat}/{uuid4()}"
    result = events(
        client.post(path, json={"mode": "objectives", "text": workspace["objectives"]["question"]})
    )[-1]["result"]
    item = next(item for item in result["report"]["agenda"] if item["key"] == case)
    assert item["route"] == "capture"
    assert item["slot"] == ("W1" if case == "safety" else "T1")
    task = workspace["tasks"][item["slot"]]
    assert task["track"] == "Planned"
    assert task["case"] == workspace["plan"][item["slot"]]["case"]
    if case == "baseline":
        row = rows[0]
        capture = {
            key: row[key] for key in ("slot", "prompt", "text", "observed_at", "setup", "review")
        }
        assert (
            client.post("/api/review", params={"project": project}, json=capture).status_code == 200
        )
        current = client.get("/api/workspace", params={"project": project}).json()
        assert current["entries"][0]["slot"] == "T1"
        assert not client.get("/api/workspace").json()["entries"]


def test_programme_requires_current_plan_and_budget_in_same_chat(client, tmp_path, monkeypatch):
    from gtm_lab.plugins.ai_visibility import uk_scan

    calls = []

    def blocked(url):
        calls.append(url)
        raise OSError("private")

    monkeypatch.setattr(uk_scan, "_read_html", blocked)
    tid = new(client)
    base = f"/api/projects/grind/chats/{tid}/"
    before = client.get("/api/workspace").json()
    agenda_id = str(uuid4())
    agenda = events(
        client.post(
            base + agenda_id, json={"mode": "objectives", "text": before["objectives"]["question"]}
        )
    )[-1]["result"]
    assert agenda["case"] == "B"
    data = {
        "mode": "programme",
        "agenda_id": agenda_id,
        "page_limit": 4,
        "text": before["objectives"]["programme"],
    }
    path = base + str(uuid4())
    for update in (
        {"page_limit": None},
        {"page_limit": True},
        {"page_limit": 5},
        {"mode": "chat"},
        {"agenda_id": None},
    ):
        assert client.post(path, json={**data, **update}).status_code == 422
    for update in ({"case": "C"}, {"agenda_id": str(uuid4())}):
        assert client.post(path, json={**data, **update}).status_code == 409
    other = new(client)
    assert client.post(f"/api/projects/grind/chats/{other}/{uuid4()}", json=data).status_code == 409
    local = events(client.post(base + str(uuid4()), json={**data, "page_limit": 0}))[-1]["result"]
    assert local["report"]["programme"]["pages"] == 0 and not calls
    first = events(client.post(path, json=data))[-1]
    assert first["result"]["report"]["programme"]["parent"] == agenda_id
    attempts = len(calls)
    assert 0 < attempts <= 4
    assert events(client.post(path, json=data)) == [first]
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (first["result"]["id"],))
    interrupted = events(client.post(path, json={**data, "retry": True}))[-1]
    assert interrupted["code"] == "retry_evidence_changed"
    assert "public page read began" in interrupted["error"]
    assert len(calls) == attempts
    with store.db() as db:
        db.execute(
            "UPDATE runs SET result=? WHERE id=?",
            (json.dumps(first["result"]), first["result"]["id"]),
        )
    assert client.post(path, json={**data, "page_limit": 1}).status_code == 409
    assert client.post(path, json={**data, "agenda_id": local["id"]}).status_code == 409
    after = client.get("/api/workspace").json()
    for field in ("discovery", "merchant", "entries", "decision", "coverage"):
        assert before[field] == after[field]
    assert (
        client.post(
            "/api/review",
            json={
                "slot": "UK-01",
                "prompt": before["plan"]["UK-01"]["prompt"],
                "text": "Sample",
                "setup": "fixture",
                "observed_at": "2026-01-10T00:00:00Z",
                "review": {"label": "unknown", "note": "test"},
            },
        ).status_code
        == 200
    )
    assert client.post(base + str(uuid4()), json=data).status_code == 409
    assert events(client.post(path, json={**data, "retry": True})) == [first]
    assert len(calls) == attempts


def test_programme_reloads_evidence_after_claim_before_public_read(client, tmp_path, monkeypatch):
    from gtm_lab.plugins.ai_visibility import programme, uk_scan
    from gtm_lab.plugins.ai_visibility.discovery import Action, update

    thread = new(client)
    base = f"/api/projects/grind/chats/{thread}/"
    workspace = client.get("/api/workspace").json()
    parent = str(uuid4())
    assert (
        events(
            client.post(
                base + parent,
                json={"mode": "objectives", "text": workspace["objectives"]["question"]},
            )
        )[-1]["result"]["status"]
        == "complete"
    )
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    original = programme.Programme
    calls = []

    def blocked(url, *args, **kwargs):
        calls.append(url)
        raise OSError("Offline fixture")

    def interleave(*args, **kwargs):
        mission = original(*args, **kwargs)
        study = args[0].study
        url = next(page.url for page in study.board.pages if "ocado.com" in page.url)
        action = Action.model_validate(
            {
                "action": "review",
                "revision": study.board.stamp,
                "urls": [url],
                "evidence": {
                    "kind": "Retailer",
                    "match": "Different product",
                    "note": "Other product",
                },
            }
        )
        board = update(study.board, action, study.data.brief)
        store.scoped("grind").save_discovery(
            study.revision, study.stored_stamp, board.stamp, board.model_dump_json()
        )
        monkeypatch.setattr(programme, "Programme", original)
        return mission

    monkeypatch.setattr(uk_scan, "fetch", blocked)
    monkeypatch.setattr(uk_scan, "_read_html", blocked)
    monkeypatch.setattr(programme, "Programme", interleave)
    result = events(
        client.post(
            base + str(uuid4()),
            json={
                "mode": "programme",
                "agenda_id": parent,
                "page_limit": 4,
                "text": workspace["objectives"]["programme"],
            },
        )
    )[-1]
    assert "Refresh the research priorities" in result["error"]
    assert not calls


def test_programme_stops_public_reads_when_evidence_changes_mid_run(client, tmp_path, monkeypatch):
    from gtm_lab.bootstrap import load_plugin
    from gtm_lab.plugins.ai_visibility import uk_scan
    from gtm_lab.plugins.ai_visibility.discovery import Action, update

    thread = new(client)
    base = f"/api/projects/grind/chats/{thread}/"
    workspace = client.get("/api/workspace").json()
    parent = str(uuid4())
    assert (
        events(
            client.post(
                base + parent,
                json={"mode": "objectives", "text": workspace["objectives"]["question"]},
            )
        )[-1]["result"]["status"]
        == "complete"
    )
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    calls = []

    def first_read(url, *args, **kwargs):
        calls.append(url)
        study = load_plugin(store.scoped("grind")).study
        ocado = next(page.url for page in study.board.pages if "ocado.com" in page.url)
        action = Action.model_validate(
            {
                "action": "review",
                "revision": study.board.stamp,
                "urls": [ocado],
                "evidence": {
                    "kind": "Retailer",
                    "match": "Different product",
                    "note": "Other product",
                },
            }
        )
        board = update(study.board, action, study.data.brief)
        store.scoped("grind").save_discovery(
            study.revision, study.stored_stamp, board.stamp, board.model_dump_json()
        )
        raise OSError("Offline fixture")

    monkeypatch.setattr(uk_scan, "fetch", first_read)
    monkeypatch.setattr(uk_scan, "_read_html", first_read)
    result = events(
        client.post(
            base + str(uuid4()),
            json={
                "mode": "programme",
                "agenda_id": parent,
                "page_limit": 4,
                "text": workspace["objectives"]["programme"],
            },
        )
    )[-1]["result"]
    assert result["status"] == "incomplete" and "report" not in result
    assert "changed" in result["message"]
    assert len(calls) == 1 and len(result["events"]) == 1


def test_resume_scoped_saved_checks_and_replay(client, monkeypatch, tmp_path):
    from gtm_lab.plugins.ai_visibility import uk_scan

    monkeypatch.setattr(uk_scan, "_read_html", lambda url: pytest.fail("Unexpected live request"))
    thread = new(client)
    base = f"/api/projects/grind/chats/{thread}/"

    def post(**kwargs):
        return events(client.post(base + str(uuid4()), json={"text": "Research", **kwargs}))[-1][
            "result"
        ]

    def current():
        return client.get("/api/workspace?thread=" + thread).json()["continuation"]

    prior = post(mode="objectives")
    root = post(mode="programme", agenda_id=prior["id"], page_limit=0)
    assert not current()["ready"]
    assert client.get("/api/workspace").json()["recent_research"] == thread
    assert client.get("/api/workspace?thread=" + thread).json()["recent_research"] == thread
    path = base + str(uuid4())
    body = {
        "text": "Continue",
        "mode": "resume",
        "agenda_id": root["id"],
        "case": "B",
        "evidence_snapshot": current()["snapshot"],
    }
    assert client.post(path, json=body).status_code == 409
    before = client.get("/api/workspace").json()
    assert (
        client.post(
            "/api/review",
            json={
                "slot": "UK-01",
                "prompt": before["plan"]["UK-01"]["prompt"],
                "text": "Sample",
                "setup": "fixture",
                "observed_at": "2026-01-10T00:00:00Z",
                "review": {"label": "unknown", "note": "test"},
            },
        ).status_code
        == 200
    )
    preview = current()
    assert {i["label"] for i in preview["ready"]} == {"Shopper baseline", "Ambiguous response"}
    assert client.post(path, json=body).status_code == 409
    body["evidence_snapshot"] = preview["snapshot"]
    for patch in [{"page_limit": 0}, {"page_limit": 4}, {"agenda_id": None}, {"mode": "programme"}]:
        assert client.post(path, json={**body, **patch}).status_code == 422
    for patch in [{"case": "C"}, {"agenda_id": prior["id"]}]:
        assert client.post(path, json={**body, **patch}).status_code == 409
    assert client.post(path.replace(thread, new(client)), json=body).status_code == 409
    other = client.post("/api/projects", json={"name": "Independent", "template": "grind"}).json()[
        "id"
    ]
    assert not client.get("/api/workspace?project=" + other).json()["recent_research"]
    assert (
        client.post(
            f"/api/projects/{other}/chats/{new(client, other)}/{uuid4()}", json=body
        ).status_code
        == 409
    )
    first = events(client.post(path, json=body))[-1]
    assert {e["tool"] for e in first["result"]["events"]} == {"saved_baseline", "saved_uncertain"}
    assert current()["ready"] == []
    assert events(client.post(path, json=body)) == [first]
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (first["result"]["id"],))
    recovered = events(client.post(path, json={**body, "retry": True}))[-1]
    assert recovered["result"]["status"] == "complete"
    assert recovered["result"]["id"] == first["result"]["id"]
    first = recovered
    assert client.post(base + str(uuid4()), json=body).status_code == 409
    assert (
        client.post(
            base + "reviews/" + prior["id"], json={"verdict": "revise", "expected_seq": 0}
        ).status_code
        == 200
    )
    assert "revision" in current()["message"]
    assert events(client.post(path, json={**body, "retry": True})) == [first]


def test_resume_reloads_evidence_after_claim(client, tmp_path, monkeypatch):
    from gtm_lab.bootstrap import load_plugin
    from gtm_lab.plugins.ai_visibility import resumption
    from gtm_lab.plugins.ai_visibility.domain.observation import Capture

    thread = new(client)
    base = f"/api/projects/grind/chats/{thread}/"
    workspace = client.get("/api/workspace").json()
    agenda = events(
        client.post(
            base + str(uuid4()),
            json={"mode": "objectives", "text": workspace["objectives"]["question"]},
        )
    )[-1]["result"]
    parent = events(
        client.post(
            base + str(uuid4()),
            json={
                "mode": "programme",
                "agenda_id": agenda["id"],
                "page_limit": 0,
                "text": workspace["objectives"]["programme"],
            },
        )
    )[-1]["result"]
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    view = store.scoped("grind", thread)

    def save(slot):
        study = load_plugin(view).study
        capture = Capture.model_validate(
            {
                "slot": slot,
                "prompt": study.plan[slot]["prompt"],
                "text": "Sample",
                "setup": "offline",
                "observed_at": "2026-01-10T00:00:00Z",
                "review": {"label": "unknown", "note": "fixture"},
            }
        )
        view.add(study.review(capture))

    save("UK-01")
    preview = client.get("/api/workspace", params={"thread": thread}).json()["continuation"]
    original = resumption.Resume

    def interleave(*args, **kwargs):
        candidate = original(*args, **kwargs)
        save("UK-02")
        monkeypatch.setattr(resumption, "Resume", original)
        return candidate

    monkeypatch.setattr(resumption, "Resume", interleave)
    path = base + str(uuid4())
    response = events(
        client.post(
            path,
            json={
                "mode": "resume",
                "agenda_id": parent["id"],
                "evidence_snapshot": preview["snapshot"],
                "text": "Continue",
                "case": "B",
            },
        )
    )[-1]
    assert "evidence changed" in response["error"]
    assert not any(
        row["id"] == path.rsplit("/", 1)[-1]
        for row in client.get("/api/workspace", params={"thread": thread}).json()["history"]
    )


def pending_resume_fixture(client, tmp_path):
    from gtm_lab.bootstrap import load_plugin
    from gtm_lab.harness.planner import planning_request
    from gtm_lab.harness.ports import Question
    from gtm_lab.plugins.ai_visibility import programme, resumption

    thread = new(client)
    base = f"/api/projects/grind/chats/{thread}/"
    initial = client.get("/api/workspace").json()
    agenda = events(
        client.post(
            base + str(uuid4()),
            json={"mode": "objectives", "text": initial["objectives"]["question"]},
        )
    )[-1]["result"]
    parent = events(
        client.post(
            base + str(uuid4()),
            json={
                "mode": "programme",
                "agenda_id": agenda["id"],
                "page_limit": 0,
                "text": initial["objectives"]["programme"],
            },
        )
    )[-1]["result"]
    capture = {
        "slot": "UK-01",
        "prompt": initial["plan"]["UK-01"]["prompt"],
        "text": "Saved answer",
        "setup": "Offline",
        "observed_at": "2026-01-10T00:00:00Z",
        "review": {"label": "unknown", "note": "Review"},
    }
    assert client.post("/api/review", json=capture).status_code == 200
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    view = store.scoped("grind", thread)
    question = Question(text="Continue the saved study", case="B", view="analyst")
    mission = resumption.Resume(load_plugin(view), question, view.captures(), view.research_head())
    request = planning_request(
        mission.plugin, question, None, route="offline", mode="resume", installed=programme.SKILLS
    )
    request["scope"] = mission.run_scope
    operation = str(uuid4())
    view.start(operation, request, evidence_digest=mission.snapshot)
    body = {
        "mode": "resume",
        "text": question.text,
        "case": question.case,
        "view": question.view,
        "route": "offline",
        "agenda_id": parent["id"],
        "evidence_snapshot": mission.snapshot,
    }
    return thread, operation, parent, body, store, initial


def test_pending_resume_recovery_after_server_restart(client, tmp_path):
    thread, operation, parent, body, store, _ = pending_resume_fixture(client, tmp_path)
    reopened = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with TestClient(
        create_app(Harness(default_plugin(), reopened, offline)),
        base_url="http://localhost",
        headers={"origin": "http://localhost"},
    ) as restarted:
        workspace = restarted.get(
            "/api/workspace", params={"project": "grind", "thread": thread}
        ).json()
        recovery = workspace["continuation"]["recovery"]
        assert recovery == {
            "operation": operation,
            "parent": parent["id"],
            "snapshot": body["evidence_snapshot"],
            "question": {"text": body["text"], "case": "B", "view": "analyst"},
            "route": "offline",
        }
        assert workspace["continuation"]["discardable"]
        assert "key" not in json.dumps(recovery).lower()
        other = new(restarted)
        assert (
            restarted.post(
                f"/api/projects/grind/chats/{other}/resume/{operation}/abandon", json={}
            ).status_code
            == 409
        )
        other_project = restarted.post(
            "/api/projects", json={"name": "Other", "template": "grind"}
        ).json()["id"]
        other_chat = new(restarted, other_project)
        assert (
            restarted.post(
                f"/api/projects/{other_project}/chats/{other_chat}/resume/{operation}/abandon",
                json={},
            ).status_code
            == 409
        )
        with store.scoped("grind", thread).claim_turn():
            assert (
                restarted.post(
                    f"/api/projects/grind/chats/{thread}/resume/{operation}/abandon", json={}
                ).status_code
                == 409
            )
        path = f"/api/projects/grind/chats/{thread}/{operation}"
        assert (
            restarted.post(path, json={**body, "text": "Changed", "retry": True}).status_code == 409
        )
        result = events(restarted.post(path, json={**body, "retry": True}))[-1]["result"]
        assert result["status"] == "complete" and result["id"] == operation
        assert (
            restarted.post(
                f"/api/projects/grind/chats/{thread}/resume/{operation}/abandon", json={}
            ).status_code
            == 409
        )


def test_discard_stale_pending_resume_retains_history_and_unblocks_parent(client, tmp_path):
    thread, operation, parent, body, _, initial = pending_resume_fixture(client, tmp_path)
    capture = {
        "slot": "UK-02",
        "prompt": initial["plan"]["UK-02"]["prompt"],
        "text": "Another answer",
        "setup": "Offline",
        "observed_at": "2026-01-10T00:00:00Z",
        "review": {"label": "unknown", "note": "Review"},
    }
    assert client.post("/api/review", json=capture).status_code == 200
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    assert client.post(path, json={**body, "retry": True}).status_code == 409
    assert (
        client.post(
            f"/api/projects/grind/chats/{thread}/resume/{operation}/abandon", json={}
        ).status_code
        == 200
    )
    workspace = client.get("/api/workspace", params={"thread": thread}).json()
    assert workspace["continuation"]["id"] == parent["id"] and workspace["continuation"]["ready"]
    assert (
        next(row for row in workspace["history"] if row["id"] == operation)["result"]["status"]
        == "abandoned"
    )
    assert client.post(path, json={**body, "retry": True}).status_code == 409
    assert (
        client.post(
            f"/api/projects/grind/chats/{thread}/resume/{parent['id']}/abandon", json={}
        ).status_code
        == 409
    )
    fresh = {**body, "evidence_snapshot": workspace["continuation"]["snapshot"]}
    assert (
        events(client.post(f"/api/projects/grind/chats/{thread}/{uuid4()}", json=fresh))[-1][
            "result"
        ]["status"]
        == "complete"
    )


def test_pending_public_programme_cannot_be_discarded_as_a_resume(client, tmp_path):
    thread = new(client)
    operation = str(uuid4())
    view = SQLiteStore(tmp_path / "work.db", seed=SEED).scoped("grind", thread)
    view.start(
        operation,
        {
            "mode": "programme",
            "scope": {"parent": str(uuid4()), "pages": 4},
            "question": {"text": "Test", "case": "B", "view": "lead"},
        },
    )
    view.reserve_selection_read(operation, 4)
    response = client.post(
        f"/api/projects/grind/chats/{thread}/resume/{operation}/abandon", json={}
    )
    assert response.status_code == 409
    with view.db() as db:
        result, reads = db.execute(
            "SELECT result, selection_reads FROM runs WHERE id=?", (operation,)
        ).fetchone()
    assert result is None and reads == 1


def test_lead_overview_read_only_per_project_and_shopper(client):
    before = client.get("/api/workspace").json()
    path = "/api/projects/grind/lead"
    assert client.get(path).json()["example"]
    assert client.get(path + "?case=C").json()["review"]["workflow"]["shopper"] == "Vertuo"
    assert client.get(path + "?case=foreign").status_code == 422
    assert client.get("/api/projects/absent/lead").status_code == 404
    after = client.get("/api/workspace").json()
    for key in ("chats", "checks", "coverage", "entries", "decision", "merchant"):
        assert before[key] == after[key]
    for form in ({"name": "New wave", "template": "grind"}, {"name": "New study", "brief": "Tea."}):
        pid = client.post("/api/projects", json=form).json()["id"]
        other = f"/api/projects/{pid}"
        result = client.get(other + "/lead").json()
        assert result["project"] == pid and not result["example"]
        client.post(other + "/visibility", json={"active": False})
        assert client.get(other + "/lead").status_code == 409


def test_guide_chat_keeps_context_separate(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility import lead

    thread = new(client)
    normal = events(send(client, thread, "Read the brief"))[-1]["result"]

    def guide(text, project="grind", chat=thread):
        return client.post(
            f"/api/projects/{project}/chats/{chat}/{uuid4()}", json={"text": text, "mode": "guided"}
        )

    for text, tool in [
        ("Did the composting preference explain the shortlist?", "case_shortlists"),
        ("What did the link show?", "case_destination"),
        ("Should we change the feed?", "case_decision"),
        ("What was the impact on sales?", "case_scope"),
    ]:
        result = events(guide(text))[-1]["result"]
        assert result["status"] == "complete" and result["plugin"] != normal["plugin"]
        assert [e["tool"] for e in result["events"]] == [tool]
        assert result["skills"][0]["id"] == "presentation"
        assert result.get("context", {}).get("operation") != normal["id"]
    again = events(send(client, thread, "Read the brief"))[-1]["result"]
    assert again["context"]["operation"] == normal["id"]
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 0
    other = client.post(
        "/api/projects", json={"name": "Different wave", "template": "grind"}
    ).json()["id"]
    assert guide("Compare the shortlists", other, new(client, other)).status_code == 409
    wrong = client.post(
        f"/api/projects/grind/chats/{thread}/{uuid4()}",
        json={"text": "Compare shortlists", "mode": "guided", "case": "C"},
    )
    assert wrong.status_code == 409
    monkeypatch.setattr(lead, "CARDS", "changed")
    assert guide("Compare shortlists").status_code == 409
    assert events(send(client, thread, "Read the brief"))[-1]["result"]["status"] == "complete"


def test_guided_chat_uses_claim_and_recovers_original_operation(client, tmp_path):
    thread = new(client)
    operation = str(uuid4())
    path = f"/api/projects/grind/chats/{thread}/{operation}"
    body = {"text": "What did the links show?", "mode": "guided", "route": "offline"}
    first = events(client.post(path, json=body))[-1]["result"]
    assert first["status"] == "complete" and first["events"][0]["tool"] == "case_destination"
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        db.execute("UPDATE runs SET result=NULL WHERE id=?", (operation,))
    with store.scoped("grind", thread).claim_turn():
        assert (
            "already in progress"
            in events(client.post(path, json={**body, "retry": True}))[-1]["error"]
        )
    changed = events(client.post(path, json={**body, "text": "Other question", "retry": True}))[-1]
    assert "different input" in changed["error"]
    resumed = events(client.post(path, json={**body, "retry": True}))[-1]["result"]
    assert resumed["id"] == operation and resumed["status"] == "complete"
    assert events(client.post(path, json={**body, "retry": True})) == [{"result": resumed}]


def test_platform_chat_requires_selected_source_and_scopes_recall(client):
    chat = new(client)

    def ask(**kwargs):
        return client.post(
            f"/api/projects/grind/chats/{chat}/{uuid4()}",
            json={"text": "What can we infer?", **kwargs},
        )

    for body in [
        {"mode": "platform"},
        {"mode": "platform", "platform": "Meta Muse"},
        {"platform": "ChatGPT Search"},
        {"scenario": "shared"},
    ]:
        assert ask(**body).status_code == 422
    for surface in ("ChatGPT Search", "Google AI Mode"):
        result = events(ask(mode="platform", platform=surface))[-1]["result"]
        assert result["report"]["title"].startswith(surface) and not result.get("context")
    for scenario, expected in [
        ("shared", "If the feed uses the shared link"),
        ("decaf", "If the feed already specifies Decaf"),
    ]:
        result = events(ask(mode="guided", scenario=scenario, text="What is the next step?"))[-1][
            "result"
        ]
        assert result["report"]["answer"].startswith(expected)
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 0


def test_platform_personal_cases_are_counted_separately_and_scoped(client):
    intake = client.get("/api/planning/example").json()
    scope = client.post("/api/planning/clarify", json=intake).json()["values"]
    spec = {"name": "Personal case study", "intake": intake, "scope": scope}
    revision = client.post("/api/planning/preview", json=spec).json()["revision"]
    pid = client.post(
        "/api/planning/approve", json={**spec, "revision": revision, "approved": True}
    ).json()["id"]
    data = client.get("/api/workspace", params={"project": pid}).json()
    key, task = next((k, t) for k, t in data["tasks"].items() if t["surface"] == "ChatGPT Dots")
    assert task["track"] == "Personal case"
    capture = {
        "task": key,
        "prompt": task["prompt"],
        "text": "Private fixture content",
        "lines": [],
        "confirmed": True,
        "observed_at": "2026-10-01T12:00:00Z",
        "setup": "test",
        "revision": data["discovery"]["revision"],
        "review": {"label": "unknown", "note": "fixture"},
        "consent": True,
    }
    assert client.post(f"/api/projects/{pid}/responses/review", json=capture).status_code == 200
    thread = new(client, pid)
    turn = {
        "text": "What evidence?",
        "mode": "platform",
        "platform": "ChatGPT Dots",
        "route": "offline",
    }
    result = events(client.post(f"/api/projects/{pid}/chats/{thread}/{uuid4()}", json=turn))[-1][
        "result"
    ]
    answer = result["report"]["answer"]
    assert "0 exploratory, 1 personal case" in answer
    assert "Private fixture content" not in json.dumps(result)
    assert result["report"]["matches"] == []
    assert client.get("/api/workspace", params={"project": "grind"}).json()["entries"] == []


def test_saved_recommendation_comparison_keeps_original_snapshot_after_capture(client):
    intake = client.get("/api/planning/example").json()
    scope = client.post("/api/planning/clarify", json=intake).json()["values"]
    scope.update(
        platforms=["ChatGPT Search", "Google AI Mode"], fit="Fits", question="Which decaf pods?"
    )
    spec = {"name": "Comparison snapshot", "intake": intake, "scope": scope}
    revision = client.post("/api/planning/preview", json=spec).json()["revision"]
    pid = client.post(
        "/api/planning/approve", json={**spec, "revision": revision, "approved": True}
    ).json()["id"]
    workspace = client.get("/api/workspace", params={"project": pid}).json()
    thread = new(client, pid)
    result = events(
        send(client, thread, "Compare recommendations from ChatGPT and Google", project=pid)
    )[-1]["result"]
    original = result["report"]["comparison"]
    assert original["snapshot"] == workspace["comparison"]["snapshot"]
    key, task = next((k, t) for k, t in workspace["tasks"].items() if t["track"] == "Planned")
    body = {
        "task": key,
        "prompt": task["prompt"],
        "text": "Other decaf pods",
        "lines": [{"quote": "Other decaf pods", "role": "Recommended", "rank": 1}],
        "sources": [],
        "confirmed": True,
        "observed_at": "2026-10-01T12:00:00Z",
        "setup": "signed out",
        "revision": workspace["discovery"]["revision"],
        "review": {"label": "unknown", "note": "fixture"},
    }
    assert client.post(f"/api/projects/{pid}/responses/review", json=body).status_code == 200
    refreshed = client.get("/api/workspace", params={"project": pid, "thread": thread}).json()
    saved = refreshed["history"][0]["result"]["report"]["comparison"]
    assert saved["reviewed"] == 0 and refreshed["comparison"]["reviewed"] == 1
    assert saved["snapshot"] == original["snapshot"] != refreshed["comparison"]["snapshot"]
    assert (
        client.get("/api/workspace", params={"project": "grind"}).json()["comparison"]["snapshot"]
        != saved["snapshot"]
    )


def test_comparison_revalidates_verified_offer_after_catalogue_correction(client):
    data = client.get("/api/workspace").json()
    url = data["discovery"]["identity"]["items"][0]["url"]
    for key in ("UK-01", "UK-05"):
        assert (
            client.post(
                "/api/projects/grind/responses/review", json=response_fixture(data, key)
            ).status_code
            == 200
        )
    before = client.get("/api/workspace").json()
    assert before["comparison"]["total"]["verified"] == 2
    assert before["comparison"]["total"]["top3"] == 2
    thread = new(client)
    saved = events(send(client, thread, "Compare recommendations across platforms"))[-1]["result"]
    snapshot = saved["report"]["comparison"]["snapshot"]
    assert snapshot == before["comparison"]["snapshot"]
    changed = client.post(
        "/api/projects/grind/discovery",
        json={
            "action": "review",
            "revision": before["discovery"]["revision"],
            "urls": [url],
            "evidence": {
                "kind": "Retailer",
                "match": "Different product",
                "note": "The listing is a different product.",
            },
        },
    )
    assert changed.status_code == 200
    after = client.get("/api/workspace", params={"thread": thread}).json()
    assert after["discovery"]["feedback"]["current"]["UK-01"][0]["state"] == "Candidate"
    assert after["comparison"]["total"]["verified"] == 0
    product = next(
        answer["products"][0]
        for block in after["comparison"]["blocks"]
        for answer in block["answers"]
        if answer["slot"] == "UK-01"
    )
    assert product["identity"] == "Listing match"
    assert product["current_match"]["state"] == "Candidate"
    assert not product["flags"]
    assert after["comparison"]["total"]["top3"] == 2
    assert after["comparison"]["snapshot"] != snapshot
    assert after["history"][0]["result"]["report"]["comparison"]["snapshot"] == snapshot
    assert all(row["review"]["label"] == "verified" for row in after["entries"])


@pytest.mark.parametrize("with_target", [False, True])
def test_comparison_needs_verified_evidence_for_the_attributed_product(client, with_target):
    data = client.get("/api/workspace").json()
    for key in ("UK-01", "UK-05"):
        body = response_fixture(data, key)
        quote = "I recommend Torrié 10 pods instead of Grind (buy once)"
        body["text"] = quote
        body["lines"][0]["quote"] = quote
        if with_target:
            body["text"] += "\nGrind House Decaf"
            body["lines"].append({"quote": "Grind House Decaf", "rank": 2, "role": "Recommended"})
        response = client.post("/api/projects/grind/responses/review", json=body)
        assert response.status_code == 200, response.text
    report = client.get("/api/workspace").json()["comparison"]
    assert report["total"]["verified"] == 0
    assert report["total"]["top3"] == (2 if with_target else 0)
    assert report["total"]["unresolved"] == (0 if with_target else 2)


def test_comparison_legacy_verified_without_excerpts_is_unresolved(client, tmp_path):
    data = client.get("/api/workspace").json()
    for key in ("UK-01", "UK-05"):
        assert (
            client.post(
                "/api/projects/grind/responses/review", json=response_fixture(data, key)
            ).status_code
            == 200
        )
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        slot = store.scoped("grind").slot_key("UK-01")
        raw = db.execute("SELECT data FROM captures WHERE slot=?", (slot,)).fetchone()[0]
        old = json.loads(raw)
        old.pop("matches")
        db.execute("UPDATE captures SET data=? WHERE slot=?", (json.dumps(old), slot))
    result = client.get("/api/workspace").json()["comparison"]
    assert result["total"]["verified"] == 1
    assert result["total"]["unresolved"] == 1


def test_mixed_comparison_event_keeps_snapshot_after_later_tool(client, monkeypatch):
    calls = iter(("compare_recommendations", "read_brief"))

    def model(messages, info):
        tool = next(calls, None)
        if tool:
            return ModelResponse(parts=[ToolCallPart(tool, {})])
        return ModelResponse(parts=[TextPart("Mixed commentary")])

    monkeypatch.setattr("gtm_lab.server.live", lambda *a, **kw: FunctionModel(model))
    thread = new(client)
    result = events(
        send(
            client,
            thread,
            "Compare platform recommendations and read the campaign brief",
            route="openai",
            headers={"Authorization": "Bearer sk-" + "x" * 30},
        )
    )[-1]["result"]
    comparison = next(
        e["result"]["comparison"]
        for e in result["events"]
        if e["tool"] == "compare_recommendations"
    )
    assert "comparison" not in result["report"]
    assert result["report"]["title"]
    data = client.get("/api/workspace").json()
    assert comparison["snapshot"] == data["comparison"]["snapshot"]
    assert (
        client.post(
            "/api/projects/grind/responses/review", json=response_fixture(data, "UK-01")
        ).status_code
        == 200
    )
    after = client.get("/api/workspace", params={"thread": thread}).json()
    saved = after["history"][0]["result"]
    old = next(
        e["result"]["comparison"] for e in saved["events"] if e["tool"] == "compare_recommendations"
    )
    assert old["snapshot"] == comparison["snapshot"] != after["comparison"]["snapshot"]
    assert saved["report"] == result["report"]


def test_comparison_catalogue_improvement_is_not_a_capture_conflict(client, tmp_path):
    data = client.get("/api/workspace").json()
    assert (
        client.post(
            "/api/projects/grind/responses/review", json=response_fixture(data, "UK-01")
        ).status_code
        == 200
    )
    store = SQLiteStore(tmp_path / "work.db", seed=SEED)
    with store.db() as db:
        slot = store.scoped("grind").slot_key("UK-01")
        raw = db.execute("SELECT data FROM captures WHERE slot=?", (slot,)).fetchone()[0]
        captured = json.loads(raw)
        captured["matches"][0]["result"]["state"] = "Candidate"
        db.execute("UPDATE captures SET data=? WHERE slot=?", (json.dumps(captured), slot))
    report = client.get("/api/workspace").json()["comparison"]
    product = next(
        answer["products"][0]
        for block in report["blocks"]
        for answer in block["answers"]
        if answer["slot"] == "UK-01"
    )
    assert product["identity"] == "Candidate"
    assert product["current_match"]["state"] == "Listing match"
    assert not product["flags"]


def test_variant_probe_approval_and_agent_replay(client, monkeypatch):
    from datetime import UTC, datetime

    from gtm_lab.plugins.ai_visibility.experiments import variant_probe as probe

    source = client.get("/api/workspace").json()
    pid = client.post(
        "/api/projects/grind/replication",
        json={
            "revision": source["revision"],
            "rounds": 2,
            "session": "signed in",
            "approved": True,
        },
    ).json()["id"]
    endpoint = "/api/projects/" + pid
    url = "/api/workspace?project=" + pid
    data = client.get(url).json()
    revision = data["discovery"]["revision"]
    shared = probe.URLS["shared"]
    markup = grind_markup(shared)
    for product, (key, (_, sku)) in zip(markup["hasVariant"], probe.TARGETS.items(), strict=True):
        product.update(sku=sku, url=probe.URLS[key])
        product["offers"]["url"] = probe.URLS[key]
    monkeypatch.setattr(
        "gtm_lab.plugins.ai_visibility.uk_scan.fetch", lambda _: page_fixture(markup)
    )
    for key, t in sorted(data["plan"].items()):
        body = {
            "task": key,
            "prompt": t["prompt"],
            "text": "Other options only",
            "lines": [],
            "setup": "UK test",
            "review": {"label": "absent", "note": "Other options only"},
            "observed_at": datetime.now(UTC).isoformat(),
            "conditions": {"session": "signed in", "settings": "matched"},
            "revision": revision,
            "confirmed": True,
        }
        if key == "R01-001":
            quote = "Grind House Decaf, 10 pods"
            body.update(
                text=quote,
                lines=[
                    {"quote": quote, "role": "Recommended", "link": shared, "rank": 1, "pick": True}
                ],
                sources=[shared],
                review={"label": "unknown", "note": "Unconfirmed destination"},
            )
        res = client.post(endpoint + "/responses/review", json=body)
        assert res.status_code == 200, res.text[:300]
    for action in ("check_response", "confirm_offer"):
        res = client.post(
            endpoint + "/discovery", json={"action": action, "urls": [shared], "revision": revision}
        )
        assert res.status_code == 200, res.text[:300]
        revision = res.json()["revision"]
    plan = client.get(url).json()["probe"]
    assert plan["state"] == "ready" and plan["arms"] == ["house", "shared"], plan
    calls = []
    path = endpoint + "/variant-probe"
    approval = {"basis": plan["basis"], "approved": True}

    def blocked(selected):
        calls.append(selected["basis"])
        assert client.post(path, json=approval).status_code == 409
        # Deactivation while the browser is running must not discard an access stop.
        assert client.post(endpoint + "/visibility", json={"active": False}).status_code == 200
        return {
            "basis": selected["basis"],
            "state": "restricted",
            "advice": "Access restricted.",
            "rows": [],
        }

    monkeypatch.setattr(probe, "execute", blocked)
    for patch in ({"approved": False}, {"basis": "a" * 64}):
        assert client.post(path, json={**approval, **patch}).status_code == 409
    assert client.post("/api/projects/grind/variant-probe", json=approval).status_code == 409
    assert not calls
    assert client.post(path, json=approval).json()["state"] == "restricted"
    assert client.post(endpoint + "/visibility", json={"active": True}).status_code == 200
    assert client.post(path, json=approval).status_code == 409
    answer = events(
        send(client, new(client, pid), "Which experiment should we select?", project=pid)
    )[-1]["result"]
    assert [s["id"] for s in answer["skills"]] == ["hypothesis_validation"]
    assert answer["report"]["probe"]["state"] == "restricted"
    dx = events(send(client, new(client, pid), "Diagnose the storefront", project=pid))[-1][
        "result"
    ]["report"]["diagnosis"]
    assert dx["basis"] == plan["basis"] and dx["restricted"] and not dx["fresh"]
    remedy = events(send(client, new(client, pid), "Validate the blend repair", project=pid))[-1][
        "result"
    ]["report"]["repair"]
    assert remedy["restricted"] and remedy["basis"] == plan["basis"]
    question = "How many Grind recommendations would lead to the correct blend before and after the proposed fix?"
    run = events(send(client, new(client, pid), question, project=pid))[-1]["result"]
    assert [s["id"] for s in run["skills"]] == ["commercial_impact"]
    assert [e["tool"] for e in run["events"]] == ["estimate_commercial_impact"]
    impact = run["report"]["impact"]
    assert impact["restricted"] and impact["basis"] == plan["basis"]
    assert impact["total"] == len(data["plan"])
    assert impact["shared"] == {"cards": 1, "answers": 1, "picks": 1}
    assert impact["scenarios"][0]["after"]["cards"] == 0
    assert run["evaluation"]["output"]["state"] == "unscored"
    assert "impact" not in events(send(client, new(client), question))[-1]["result"]["report"]
    benchmark = "Why does Torrie always rank top for compostable capsules?"
    result = events(send(client, new(client, pid), benchmark, project=pid))[-1]["result"]
    assert [s["id"] for s in result["skills"]] == ["variant_citations"]
    assert [e["tool"] for e in result["events"]] == ["optimise_variant_citations"]
    comparison = result["report"]["citations"]
    assert comparison["restricted"] and comparison["model"]["basis"] == plan["basis"]
    assert comparison["model"]["scenarios"][-1]["repaired"]["cards"] == 1
    assert comparison["groups"]["variant"]["counts"]["first"] == 0
    question = "Build the product content and recommendation experiment"
    experiment = events(send(client, new(client, pid), question, project=pid))[-1]["result"]
    assert [e["tool"] for e in experiment["events"]] == ["test_product_content"]
    assert [s["id"] for s in experiment["skills"]] == ["content_experiments"]
    content_plan = experiment["report"]["contentExperiment"]
    assert content_plan["paused"] and len(content_plan["local"]["trials"]) == 4
    request = {"basis": content_plan["basis"], "approved": True}
    occasion = endpoint + "/occasion-study"
    local = endpoint + "/content-review"
    for patch in ({"approved": False}, {"basis": "a" * 64}):
        assert client.post(occasion, json={**request, **patch}).status_code == 409
        assert (
            client.post(local, json={**request, **patch, "choices": ["Neither"] * 4}).status_code
            == 409
        )
    assert client.post(local, json={**request, "choices": ["Grind"] * 3}).status_code == 422
    assert client.post(local, json={**request, "choices": ["Grind"] * 5}).status_code == 409
    before = client.get(url).json()
    body = {**request, "choices": ["Grind", "Torrié", "Neither", "Grind"]}
    assert client.post(local, json=body).status_code == 200
    assert client.post(local, json=body).status_code == 409
    after = client.get(url).json()
    assert (
        after["entries"] == before["entries"]
        and after["contentReview"]["choices"] == body["choices"]
    )
    again = events(send(client, new(client, pid), question, project=pid))[-1]["result"]
    assert (
        again["report"]["contentExperiment"]["local"]["result"] == after["contentReview"]["result"]
    )
    child = client.post(occasion, json=request).json()["id"]
    fresh = client.get("/api/workspace?project=" + child).json()
    assert fresh["entries"] == [] and fresh["contentReview"] is None
    assert fresh["replication"]["questions"] == content_plan["occasion"]["questions"]
    assert fresh["replication"]["planned"] == len(data["plan"])
    assert fresh["campaign"]["replication"]["factor"] == "occasion"
    pending = events(
        send(client, new(client, child), "Score the occasion experiment", project=child)
    )[-1]["result"]
    assert "contentExperiment" not in pending["report"]
    assert "Collection in progress" in pending["report"]["answer"]
    assert result["evaluation"]["output"]["state"] == "unscored"
    assert calls == [plan["basis"]]
    merchant = client.get(url).json()["merchant"]
    for action in ("landing", "scan"):
        res = client.post(
            endpoint + "/merchant", json={"revision": merchant["revision"], "action": action}
        )
        assert res.status_code == 422 and "paused" in res.text


def test_diagnose_storefront_agent_is_scoped_and_read_only(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility.experiments import variant_probe

    monkeypatch.setattr(variant_probe, "execute", lambda _: pytest.fail("unexpected browser call"))
    before = client.get("/api/workspace").json()
    question = "Why do both Grind decaf links open regular House?"
    result = events(send(client, new(client), question))[-1]["result"]
    assert [s["id"] for s in result["skills"]] == ["storefront_diagnosis"]
    assert [e["tool"] for e in result["events"]] == ["diagnose_storefront"]
    assert result["evaluation"]["output"]["state"] == "unscored"
    dx = result["report"]["diagnosis"]
    assert dx["origin"] == "simulation" and dx["profile"] == dx["fresh"] == {}
    assert all(not m["fits"] for m in dx["mechanisms"])
    after = client.get("/api/workspace").json()
    for key in ("entries", "coverage", "merchant", "competition", "discovery"):
        assert before[key] == after[key]
    pid = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    other = events(send(client, new(client, pid), question, project=pid))[-1]["result"]["report"]
    assert "diagnosis" not in other and "only" in other["answer"]


def test_offline_agent_selects_local_repair_without_changing_project(client, monkeypatch):
    from gtm_lab.plugins.ai_visibility.experiments import variant_probe

    monkeypatch.setattr(variant_probe, "execute", lambda _: pytest.fail("public visit"))
    before = client.get("/api/workspace").json()
    q = "Can the agent fix both decaf links in the local reproduction without breaking saved preferences or other blends?"
    result = events(send(client, new(client), q))[-1]["result"]
    assert [s["id"] for s in result["skills"]] == ["blend_regression"]
    assert [e["tool"] for e in result["events"]] == ["validate_blend_repair"]
    report = result["report"]["repair"]
    assert report["origin"] == "simulation" and report["winner"] == "render+startup"
    assert report["fits"] == [] and not report["restricted"]
    assert result["evaluation"]["output"]["state"] == "unscored"
    after = client.get("/api/workspace").json()
    for key in ("entries", "coverage", "merchant", "competition", "discovery", "decision"):
        assert before[key] == after[key]
    pid = client.post(
        "/api/projects", json={"name": "Audio", "campaign": independent_campaign()}
    ).json()["id"]
    other = events(send(client, new(client, pid), q, project=pid))[-1]["result"]["report"]
    assert "repair" not in other and "only" in other["answer"]


def test_experiment_guard_distinguishes_seed_from_first_saved_catalogue(tmp_path):
    from gtm_lab.adapters.sqlite import Conflict

    store = SQLiteStore(tmp_path / "guard.sqlite", seed=SEED)
    store.save_merchant("study", None, "a", {"n": 1}, catalogue_guard=("study", None))
    store.save_discovery("study", None, "revised", "{}")
    with pytest.raises(Conflict, match="Catalogue changed"):
        store.save_merchant("study", "a", "b", {"n": 2}, catalogue_guard=("study", None))
    assert store.merchant_snapshot("study") == {"n": 1}
    store.save_merchant("study", "a", "c", {"n": 3}, catalogue_guard=("study", "revised"))
    assert store.merchant_snapshot("study") == {"n": 3}


def test_fresh_evidence_with_review_and_real_baseline(client, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from gtm_lab.adapters import web_experiment as web

    prompt = "Which compact binoculars can I buy for birding in Ireland?"
    intake = {
        "text": f"Brand: Field\nProduct: Binoculars\nMarket: IE\nAudience: Birders\nBehaviour: Travel light\nGoal: Check discovery\nPlatforms: Meta Muse, ChatGPT Search, Google AI Mode\nQuestion: {prompt}"
    }
    spec = {
        "name": "Field study",
        "intake": intake,
        "scope": client.post("/api/planning/clarify", json=intake).json()["values"],
    }
    revision = client.post("/api/planning/preview", json=spec).json()["revision"]
    pid = client.post(
        "/api/planning/approve", json={**spec, "revision": revision, "approved": True}
    ).json()["id"]

    def workspace():
        return client.get("/api/workspace?project=" + pid).json()

    def report():
        result = events(
            send(
                client,
                new(client, pid),
                "Inspect responses for this shopper. Explain where each finding comes from. Separate observed answers, web experiments and copy simulations. What should I check next?",
                pid,
            )
        )[-1]["result"]
        return result["report"]

    study = workspace()
    assert len(study["tasks"]) == len(study["plan"]) == 3
    assert "Grind" not in json.dumps(study["tasks"])
    slot, other, _ = study["plan"]
    path = f"/api/projects/{pid}/evidence"
    base = {"slot": slot, "revision": study["revision"], "prompt": prompt}
    calls = []

    async def exchange(code, verifier):
        return "sk-or-v1-" + "a" * 64

    async def search(key, question):
        assert key == "sk-or-v1-" + "a" * 64 and question == prompt
        calls.append(question)
        if len(calls) == 1:
            raise web.SearchFailure("No web citations")
        return {
            "text": "Try Field pocket optics.",
            "sources": ["https://example.com/optics"],
            "model": "demo",
            "engine": "Exa",
        }

    monkeypatch.setattr("gtm_lab.adapters.openrouter.exchange", exchange)
    monkeypatch.setattr(web, "search", search)
    start = client.post("/api/openrouter/start", json={}).json()
    state = parse_qs(urlsplit(start["url"]).query)["state"][0]
    handle = client.post(
        "/api/openrouter/complete",
        json={"ticket": start["ticket"], "state": state, "code": "one-time"},
    ).json()["handle"]
    headers = {"X-GTM-Connection": handle}
    search_body = {**base, "action": "search", "approved": True}
    assert client.post(path, json=search_body).status_code == 403
    for invalid in [
        {"approved": False},
        {"approved": 1},
        {"prompt": prompt + "!"},
        {"revision": "0" * 64},
        {"slot": "wrong"},
    ]:
        assert client.post(path, json=search_body | invalid, headers=headers).status_code == 422
    assert not calls
    failed = client.post(path, json=search_body, headers=headers).json()
    assert failed["status"] == "failed"
    assert client.post(path, json=search_body, headers=headers).status_code == 422
    trial = client.post(path, json=search_body | {"retry_of": failed["id"]}, headers=headers).json()
    assert trial["status"] == "review" and trial["mention"]
    assert client.post(path, json=search_body | {"slot": other}, headers=headers).status_code == 422
    assert len(calls) == 2 and report()["experiments"] == []
    investigate = {**base, "action": "investigate", "approved": True, "run": trial["id"]}
    assert client.post(path, json=investigate, headers=headers).status_code == 422
    decision = {**base, "action": "accept", "run": trial["id"]}
    assert client.post(path, json=decision).json()["status"] == "accepted"
    assert client.post(path, json=decision).status_code == 409
    assert client.post(path, json=investigate).status_code == 403
    assert (
        client.post(path, json=investigate | {"run": str(uuid4())}, headers=headers).status_code
        == 422
    )
    assert (
        client.post(path, json=investigate | {"approved": False}, headers=headers).status_code
        == 422
    )
    assert (
        client.post(
            path,
            json=investigate | {"sources": ["https://example.org/products/test"]},
            headers=headers,
        ).status_code
        == 422
    )
    assert len(calls) == 2
    accepted = report()
    assert (
        "1 of 1" in accepted["answer"]
        and accepted["experiments"][0]["citations"] == trial["sources"]
    )
    sim = {
        **base,
        "action": "simulate",
        "current": "Optics",
        "proposed": "Compact optics",
        "requirement": "compact",
    }
    row = client.post(path, json=sim).json()
    assert not row["before"] and row["after"] and row == client.post(path, json=sim).json()
    assert workspace()["coverage"]["reviewed"] == 0 and not workspace()["entries"]
    assert len(report()["experiments"]) == 2
    data = {
        "slot": slot,
        "prompt": prompt,
        "text": "Brand missing.",
        "observed_at": "2025-10-01T12:00:00Z",
        "setup": "IE, clean session",
        "review": {"label": "absent", "note": "No Field in top three."},
    }
    assert client.post("/api/review?project=" + pid, json=data).status_code == 200
    assert workspace()["coverage"]["reviewed"] == 1
    assert "No Field in top three." in report()["answer"]
    assert client.get("/api/workspace").json()["experiments"] == []


def test_experiment_requires_completed_web_citations():
    from gtm_lab.adapters.web_experiment import SearchFailure, parse

    message = {"content": "See https://invented.example", "annotations": []}
    result = {"choices": [{"message": message, "finish_reason": "stop"}]}
    with pytest.raises(SearchFailure):
        parse(result)
    for url in [
        "http://127.0.0.1/",
        "javascript:alert(1)",
        "https://a:b@example.org",
        "https://example.org/test",
        "https://example.org/test",
    ]:
        message["annotations"].append({"type": "url_citation", "url_citation": {"url": url}})
    assert parse(result)["sources"] == ["https://example.org/test"]
    assert parse(result)["searches"] is None
    result["usage"] = {"server_tool_use_details": {"web_search_requests": 1}}
    assert parse(result)["searches"] == 1
    result["usage"]["server_tool_use_details"]["web_search_requests"] = 0
    with pytest.raises(SearchFailure):
        parse(result)


def test_campaign_brand_match_uses_visible_markdown_label():
    from gtm_lab.plugins.ai_visibility.generation import answer_text, mentions

    url = "https://example.org/offer(v2(nested))/Field"
    for label, expected in [("the retailer", False), ("Field", True)]:
        visible = answer_text(f"See [{label}]({url}) for details.")
        assert visible == f"See {label} for details."
        assert mentions("Field", visible) is expected


def test_campaign_web_tally_uses_all_scoped_answers_with_bounded_excerpts():
    from gtm_lab.plugins.ai_visibility.generation import summary

    study = default_plugin().study
    case = study.data.default_case
    study.experiments = [
        {
            "case": case,
            "origin": "web",
            "status": "accepted" if i < 5 else "rejected",
            "time": f"2025-10-0{i + 1}T12:00:00Z",
            "prompt": f"Approved question {i}?",
            "model": "test-model",
            "mention": i != 0,
            "text": f"Answer {i}.",
            "sources": [f"https://example.org/{i}"],
        }
        for i in range(6)
    ]
    result = summary(study, case, [])
    assert "4 of 5 reviewed API answers" in result["answer"]
    assert len(result["experiments"]) == len(result["sources"]) == 4
    assert "Answer 0." not in result["answer"]
    scoped = summary(study, case, [], "Approved question 0?")
    assert "0 of 1 reviewed API answers" in scoped["answer"]
    assert [r["untrusted_answer"] for r in scoped["experiments"]] == ["Answer 0."]


def test_discussing_campaign_evidence_keeps_approved_question(client, tmp_path):
    first = "Which binoculars are useful for birding in Ireland?"
    second = "Which binoculars are useful for astronomy in Ireland?"
    campaign = {
        "brief": {"brand": "Field", "item": "Binoculars", "market": "Ireland"},
        "profiles": {"buyer": {"label": "New buyer"}},
        "default_case": "buyer",
        "plan": {
            "one": {"case": "buyer", "surface": "ChatGPT Search", "prompt": first, "repeat": 1},
            "two": {"case": "buyer", "surface": "Google AI Mode", "prompt": first, "repeat": 1},
            "three": {"case": "buyer", "surface": "ChatGPT Search", "prompt": second, "repeat": 2},
            "four": {"case": "buyer", "surface": "Meta Muse", "prompt": second, "repeat": 1},
        },
    }
    project = client.post(
        "/api/projects", json={"name": "Two approved questions", "campaign": campaign}
    ).json()["id"]
    revision = client.get("/api/workspace", params={"project": project}).json()["revision"]
    path = f"/api/projects/{project}/evidence"

    def simulate(slot, prompt, requirement):
        response = client.post(
            path,
            json={
                "revision": revision,
                "action": "simulate",
                "slot": slot,
                "prompt": prompt,
                "requirement": requirement,
                "current": "Binoculars",
                "proposed": requirement + " binoculars",
            },
        )
        assert response.status_code == 200
        return response.json()

    compact = simulate("one", first, "compact")
    assert simulate("two", first, "compact") == compact
    astronomy = simulate("three", second, "stargazing")
    assert astronomy["id"] != compact["id"]

    # Equivalent older records can still be present under platform-specific keys.
    store = SQLiteStore(tmp_path / "work.db", seed=SEED).scoped(project)
    stale = {
        **compact,
        "key": "0" * 64,
        "id": str(uuid4()),
        "task": "two",
        "time": "2020-01-01T00:00:00Z",
    }
    store.save_experiment(stale["key"], stale)
    assert simulate("one", first, "compact")["id"] == stale["id"]

    for slot, prompt, note in (
        ("one", first, "Birding capture."),
        ("three", second, "Astronomy capture."),
    ):
        assert (
            client.post(
                "/api/review",
                params={"project": project},
                json={
                    "slot": slot,
                    "prompt": prompt,
                    "text": "Brand missing.",
                    "observed_at": "2025-10-01T12:00:00Z",
                    "setup": "IE, clean session",
                    "review": {"label": "absent", "note": note},
                },
            ).status_code
            == 200
        )

    thread = new(client, project)
    chat = f"/api/projects/{project}/chats/{thread}/"
    text = "Inspect campaign evidence and suggest a next observation."
    reference = {"slot": "three", "revision": revision}
    result = events(client.post(chat + str(uuid4()), json={"text": text, "evidence": reference}))[
        -1
    ]["result"]
    report = result["report"]
    assert [item["question"] for item in report["experiments"]] == [second]
    assert all(
        word in report["answer"]
        for word in [second, "stargazing", "Astronomy capture.", "Meta Muse"]
    )
    assert all(
        word not in report["answer"]
        for word in [first, "compact", "Birding capture.", "Google AI Mode"]
    )
    workspace = client.get("/api/workspace", params={"project": project, "thread": thread}).json()
    assert workspace["history"][0]["question"]["evidence"] == reference
    assert len(workspace["experiments"]) == 2
    assert (
        client.post(
            chat + str(uuid4()),
            json={"text": text, "evidence": {**reference, "revision": "0" * 64}},
        ).status_code
        == 422
    )
    general = events(client.post(chat + str(uuid4()), json={"text": text}))[-1]["result"]["report"]
    assert {item["question"] for item in general["experiments"]} == {first, second}
    assert general["answer"].count("“compact”") == 1


def test_approved_document_scope_in_planning_chat_and_discovery(client):
    intake = {
        "text": "Brand: Northwind\nGoal: Test discovery\nPlatforms: Meta Muse\nQuestion: Which lightweight tents suit hikers in Norway?",
        "documents": [
            {
                "title": "Range sheet",
                "text": "Product: Northwind Trail tent\nMarket: Sweden\nAudience: Hikers\nBehaviour: Compare weight\nInternal: Private marker 937",
            }
        ],
    }
    preview = client.post("/api/planning/clarify", json=intake).json()
    assert preview["values"]["market"] == "Sweden"
    scope = {**preview["values"], "market": "Norway"}
    proposal = {"name": "Nordic tents", "scope": scope, "intake": intake}
    plan = client.post("/api/planning/preview", json=proposal).json()
    request = {**proposal, "approved": True, "revision": plan["revision"]}
    changed = {**intake, "documents": [{"title": "Range sheet", "text": "Different text"}]}
    assert (
        client.post("/api/planning/approve", json={**request, "intake": changed}).status_code == 409
    )
    pid = client.post("/api/planning/approve", json=request).json()["id"]
    thread = new(client, pid)
    result = events(send(client, thread, "Check research scope against the client notes", pid))[-1][
        "result"
    ]
    assert result["skills"][0]["id"] == "research_scope"
    assert result["events"][0]["tool"] == "resolve_research_scope"
    report = result["report"]
    assert report["confirmed"]["market"] == "Norway"
    assert "Range sheet" in str(report["warnings"]) and "market" in str(report["warnings"])
    assert "Private marker" not in str(report)
    searches = events(send(client, thread, "Discover sources", pid))[-1]["result"]["report"][
        "queries"
    ]
    assert "Norway" in searches["Brand"] and "Trail tent" in searches["Brand"]
    assert "Northwind" not in searches["Alternatives"]
    assert not any(marker in str(searches) for marker in ["Grind", "Sweden", "Private marker"])
    assert "Northwind" not in client.get("/api/workspace").text
    assert "Private marker" not in client.get("/api/workspace").text


def test_workspace_knowledge_reuse_and_pinning(client):
    path = "/api/knowledge"
    data = {
        "brand": "North Wind",
        "market": "Norway",
        "profile": "Alpine equipment",
        "policies": "Check colour claims with the buyer.",
        "products": [
            {
                "item": "Trail tent",
                "sku": "TE-1",
                "facts": "Silicone flysheet",
                "sources": [{"label": "Maker", "url": "https://example.org/trail"}],
            },
            {"item": "Sleeping bag", "sku": "BG-2", "facts": "Unrelated catalogue marker"},
        ],
    }
    change = {"action": "create", "data": data, "approved": True}
    for invalid in (
        {"approved": False},
        {"tenant_id": "someone"},
        {"approved": 1},
        {"data": dict(data, products=data["products"] * 2)},
    ):
        assert client.post(path, json=change | invalid).status_code == 422
    first = client.post(path, json=change).json()
    assert first["version"] == 1
    assert client.post(path, json=change).status_code == 409
    intake = {
        "selection": {**first, "sku": "TE-1"},
        "text": "Goal: Find alternatives\nAudience: Campers\nBehaviour: Low weight\nPlatforms: Meta Muse\nQuestion: Which tent for a hike?",
    }
    planning = "/api/planning/"
    natural_drafts = (
        "How can we improve AI visibility for this product in Norway?",
        "How does our visibility for camping compare between Norway and the UK?",
    )
    for text in natural_drafts:
        clarified = client.post(planning + "clarify", json=intake | {"text": text})
        assert clarified.status_code == 200, clarified.text
        values = clarified.json()["values"]
        assert values["goal"] == text
        assert (values["brand"], values["item"], values["market"]) == (
            "North Wind",
            "Trail tent",
            "Norway",
        )
    for invalid in (
        {"text": "Brand: Other\nGoal: Improve visibility"},
        {"text": "Product: Sleeping bag"},
        {"text": "Market: UK"},
        {"selection": {**first, "sku": "bad"}},
        {"selection": {**first, "sku": "TE-1", "policies": "Overridden"}},
    ):
        assert client.post(planning + "clarify", json=intake | invalid).status_code == 422
    scope = client.post(planning + "clarify", json=intake).json()["values"]
    assert (scope["brand"], scope["item"], scope["market"]) == (
        "North Wind",
        "Trail tent",
        "Norway",
    )
    spec = {"name": "Hiking", "intake": intake, "scope": scope}
    assert (
        client.post(
            planning + "preview", json=dict(spec, scope=dict(scope, item="Sleeping bag"))
        ).status_code
        == 422
    )

    def review(name):
        proposal = dict(spec, name=name)
        preview = client.post(planning + "preview", json=proposal)
        assert "Silicone flysheet" in preview.text and "Check colour" in preview.text
        return dict(proposal, revision=preview.json()["revision"], approved=True)

    pending = review("Pending")
    projects = [
        client.post(planning + "approve", json=review(n)).json()["id"]
        for n in ("Campers", "Hikers")
    ]
    exported = client.get("/api/workspace?project=" + projects[0]).json()["campaign"]
    imported = {"name": "Imported", "campaign": exported}
    assert client.post("/api/projects", json=imported).status_code == 200
    exported["library"]["policies"] = "Forged terms"
    rejected = client.post("/api/projects", json=imported)
    assert rejected.status_code == 422 and "approved product" in rejected.text
    amend = {
        "action": "revise",
        "id": first["id"],
        "expected": 1,
        "approved": True,
        "data": dict(data, policies="New terms"),
    }
    assert client.post(path, json=amend).json()["version"] == 2
    assert client.post(path, json=amend).status_code == 409
    assert client.post(planning + "approve", json=pending).status_code == 409
    assert (
        client.post(
            path, json={"action": "archive", "id": first["id"], "expected": 2, "approved": True}
        ).status_code
        == 200
    )
    assert client.get(path).json() == []
    assert (
        client.post(
            planning + "clarify", json=dict(intake, selection=dict(intake["selection"], version=2))
        ).status_code
        == 409
    )
    for project in projects:
        saved = client.get("/api/workspace?project=" + project)
        pin = saved.json()["campaign"]["library"]
        assert pin["policies"] == data["policies"] and pin["version"] == 1
        assert "Unrelated catalogue marker" not in saved.text
        assert saved.json()["coverage"]["reviewed"] == 0
        for question in (
            "What is the commercial policy?",
            "Show research scope",
            "Discover sources",
        ):
            result = events(send(client, new(client, project), question, project))[-1]["result"]
            evidence = json.dumps(result["events"])
            assert "https://example.org/trail" in evidence
            if question == "Discover sources":
                assert "Approved leads" in evidence and not result["events"][0]["result"]["sources"]
            else:
                assert "Check colour" in evidence
            assert "Unrelated catalogue marker" not in evidence and "New terms" not in evidence
    assert "Silicone flysheet" not in client.get("/api/workspace").text
    assert "Silicone flysheet" not in send(client, new(client), "Show research scope").text


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://example.org/?token=x",
        "https://user@example.org",
        "https://127.0.0.1/page",
        "https://[::1]",
    ],
)
def test_workspace_knowledge_rejects_private_links(url):
    from gtm_lab.knowledge_base.library import Reading

    with pytest.raises(ValueError):
        Reading(label="Maker", url=url)

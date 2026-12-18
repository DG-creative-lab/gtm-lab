"""Exercise real project persistence and operator boundaries without calling a merchant."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from gtm_lab.adapters.models import offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.plugins.ai_visibility import decisions
from gtm_lab.server import create_app
from gtm_lab.workspace.settings import SEED


@pytest.fixture
def client(tmp_path, monkeypatch):
    from gtm_lab.plugins.ai_visibility import intent

    store = SQLiteStore(tmp_path / "campaign.db", seed=SEED)
    with TestClient(
        create_app(Harness(default_plugin(), store, offline)),
        base_url="http://localhost",
        headers={"origin": "http://localhost"},
    ) as c:
        before = c.get("/api/workspace").json()
        assert before["decision"]["status"] == "Unavailable"
        fixture = json.loads(intent.REFERENCE.read_text())
        for row in fixture["trials"]:
            row["original_affirmed"] = row["compost_affirmed"] = True
        monkeypatch.setattr(intent, "scan", lambda: fixture)
        saved = c.post(
            "/api/projects/grind/merchant",
            json={"action": "intent", "revision": before["merchant"]["revision"]},
        )
        assert saved.status_code == 200
        yield c


def get(client, project="grind"):
    return client.get("/api/workspace?project=" + project).json()["decision"]


def act(client, state, action, **kwargs):
    return client.post(
        "/api/projects/grind/decision",
        json={"revision": state["revision"], "action": action, **kwargs},
    )


APPROVAL = {
    "reviewer": "A. Reviewer",
    "owner": "Shop team",
    "reason": "Check display before changing any destination.",
    "option": "url+priority",
    "scope": "staging",
}


def readings():
    return [
        {"id": s["id"], "control": "Fail", "proposal": "Pass", "regular": "Pass"}
        for s in decisions.SCHEDULE
    ]


def ask(client):
    tid = client.post("/api/projects/grind/chats", json={"title": "Test"}).json()["id"]
    res = client.post(
        f"/api/projects/grind/chats/{tid}/{uuid4()}",
        json={"text": "Approve the campaign decision and show staging results", "route": "offline"},
    )
    import json

    result = json.loads(res.text.splitlines()[-1])["result"]
    assert [t["tool"] for t in result["events"]] == ["review_campaign_decision"]
    return result["report"]


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("Review our campaign decision and next steps", "review_campaign_decision"),
        ("Show the staging brief", "review_campaign_decision"),
        ("What did the controlled landing experiment show?", "inspect_merchant_readiness"),
        ("Compare the impact of a variant link", "simulate_interventions"),
        ("Can you simulate the landing page copy?", "check_sources"),
        ("Plan a campaign", "plan_campaign"),
    ],
)
def test_decision_routing_keeps_existing_workflows(question, tool):
    from gtm_lab.harness.ports import Question
    from gtm_lab.plugins.ai_visibility import routing

    assert routing.route(default_plugin().study, Question(text=question), []) == tool


def test_staged_workflow_and_agent(client):
    start = get(client)
    assert start["status"] == "Draft" and not start["history"]
    assert not start["brief"]["evidence"]["answers"]
    assert ask(client)["stage"] == "Draft" and get(client) == start
    approval = act(client, start, "approve", **APPROVAL)
    assert approval.status_code == 200
    approved = approval.json()
    assert approved["history"][0]["snapshot"] == start["brief"]
    assert get(client) == approved
    assert act(client, start, "approve", **APPROVAL).status_code == 409
    assert (
        act(client, approved, "measure", reference="fixture", pairs=readings()).status_code == 409
    )
    stage = act(client, approved, "start", reference="Build 7").json()
    assert stage["status"] == "In staging"
    assert ask(client)["stage"] == "In staging"
    complete = act(client, stage, "measure", reference="QA 7", pairs=readings()).json()
    assert get(client) == complete and complete["status"] == "Measured"
    assert complete["history"][-1]["result"]["verdict"] == "Advance to separate review"
    report = ask(client)
    assert "proposal 6/6" in report["answer"] and "A. Reviewer" not in str(report)
    assert "Build 7" not in str(report)
    assert act(client, complete, "start", reference="Build 8").status_code == 409
    assert not client.get("/api/workspace").json()["entries"]
    reopened = act(client, complete, "reopen", reason="Repeat").json()
    assert reopened["status"] == "Draft" and len(reopened["history"]) == 4


def test_racing_approvals(client):
    state = get(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(
            pool.map(lambda _: act(client, state, "approve", **APPROVAL).status_code, range(2))
        )
    assert sorted(replies) == [200, 409]
    assert len(get(client)["history"]) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"option": "fallback"},
        {"option": "baseline"},
        {"option": "url+priority+fallback"},
        {"scope": "production"},
        {"reviewer": "  "},
        {"owner": ""},
        {"reason": ""},
        {"snapshot": {}},
        {"status": "Approved"},
    ],
)
def test_forged_or_unqualified_approval(client, change):
    state = get(client)
    assert act(client, state, "approve", **{**APPROVAL, **change}).status_code in (409, 422)
    assert get(client) == state


def test_hold_stop_and_project_boundary(client):
    draft = get(client)
    other = client.post("/api/projects", json={"name": "Separate", "template": "grind"}).json()[
        "id"
    ]
    assert (
        client.post(
            f"/api/projects/{other}/decision",
            json={"action": "approve", "revision": draft["revision"], **APPROVAL},
        ).status_code
        == 409
    )
    hold = act(client, draft, "defer", option="url", reason="Missing preflight").json()
    assert hold["history"][-1]["option"] == "url"
    assert hold["history"][-1]["snapshot"] == draft["brief"]
    assert act(client, hold, "approve", **APPROVAL).status_code == 409
    reopened = act(client, hold, "reopen", reason="Ready").json()
    approval = act(client, reopened, "approve", **APPROVAL).json()
    stopped = act(client, approval, "stop", reason="Pause").json()
    assert stopped["status"] == "Stopped"
    assert act(client, stopped, "start", reference="A").status_code == 409
    assert get(client, other)["history"] == []


def test_changed_evidence_invalidates_authority(client):
    approved = act(client, get(client), "approve", **APPROVAL).json()
    merchant = client.get("/api/workspace").json()["merchant"]
    updated = client.post(
        "/api/projects/grind/merchant",
        json={
            "revision": merchant["revision"],
            "action": "observe",
            "selection": {"grind": "House", "variant": "House Decaf"},
        },
    )
    assert updated.status_code == 200
    stale = get(client)
    assert stale["status"] == "Review again" and stale["history"] == approved["history"]
    assert act(client, approved, "start", reference="a").status_code == 409
    assert act(client, stale, "start", reference="b").status_code == 409
    assert act(client, stale, "reopen", reason="Read changed inputs").json()["status"] == "Draft"


@pytest.mark.parametrize("start_staging", [False, True])
def test_superseded_active_decision_can_be_stopped(client, start_staging):
    approved = act(client, get(client), "approve", **APPROVAL).json()
    previous = (
        act(client, approved, "start", reference="Staging build").json()
        if start_staging
        else approved
    )
    merchant = client.get("/api/workspace").json()["merchant"]
    assert (
        client.post(
            "/api/projects/grind/merchant",
            json={
                "revision": merchant["revision"],
                "action": "observe",
                "selection": {"grind": "House", "variant": "House Decaf"},
            },
        ).status_code
        == 200
    )
    stale = get(client)
    assert stale["status"] == "Review again"
    assert act(client, previous, "stop", reason="Old revision").status_code == 409
    if start_staging:
        assert act(client, stale, "reopen", reason="Review without stopping").status_code == 409
        assert get(client) == stale
    stopped = act(client, stale, "stop", reason="Evidence changed; stop staging")
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "Stopped"
    assert stopped.json()["history"][-1]["reason"] == "Evidence changed; stop staging"
    assert act(client, stopped.json(), "start", reference="Staging build").status_code == 409
    reopened = act(client, stopped.json(), "reopen", reason="Review after stopping")
    assert reopened.status_code == 200 and reopened.json()["status"] == "Draft"


@pytest.mark.parametrize(
    ("key", "value", "verdict"),
    [
        ("proposal", "Fail", "Stop and roll back"),
        ("regular", "Fail", "Stop and roll back"),
        ("regular", "Unknown", "Inconclusive"),
        ("control", "Unknown", "Inconclusive"),
        ("proposal", "Unknown", "Inconclusive"),
        ("control", "Pass", "No improvement"),
    ],
)
def test_decision_rules(key, value, verdict):
    rows = readings()
    for r in rows:
        r[key] = value
    result = decisions.evaluate([decisions.Pair.model_validate(r) for r in rows])
    assert result["verdict"] == verdict


def test_reject_missing_reordered_duplicate_and_synthetic_results(client):
    approved = act(client, get(client), "approve", **APPROVAL).json()
    state = act(client, approved, "start", reference="Fixture").json()
    rows = readings()
    for bad in (
        rows[:-1],
        rows[::-1],
        [rows[0]] * 6,
        [{**r, "proposal": "simulation"} for r in rows],
    ):
        assert act(client, state, "measure", reference="qa", pairs=bad).status_code in {409, 422}
    assert get(client) == state
    mixed = deepcopy(rows)
    mixed[0].update(control="Pass", proposal="Fail")
    mixed[1]["regular"] = "Unknown"
    result = act(client, state, "measure", reference="qa", pairs=mixed).json()["history"][-1][
        "result"
    ]
    assert result["regressions"] == 1 and result["verdict"] == "Stop and roll back"

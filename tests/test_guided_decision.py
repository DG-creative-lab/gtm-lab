"""Regression checks for the observed baseline/proposal mix-up and the live POST stream."""

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import PartStartEvent, TextPart, ThinkingPart, ToolCallPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from gtm_lab import server
from gtm_lab.adapters.models import offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.activity import AnswerPreview
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import decisions, guided_decision, lead
from gtm_lab.workspace.settings import SEED

QUESTION = "What should the ecommerce lead test before changing the feed?"
CORRECT = (
    "Get the submitted URL first. Stop if the proposed Decaf link selects a wrong blend "
    "or the regular House control breaks. Advance to review only if Decaf and the regular House control pass all six "
    "and the shared link fails at least once. Missing results are inconclusive."
)
CONTRADICTION = CORRECT.replace("the proposed Decaf link", "either link")


@pytest.mark.parametrize(
    ("control", "proposal", "regular", "expected"),
    [
        ("Fail", "Pass", "Pass", "Advance to separate review"),
        ("Pass", "Pass", "Pass", "No improvement"),
        ("Fail", "Fail", "Pass", "Stop and roll back"),
        ("Unknown", "Pass", "Fail", "Stop and roll back"),
        ("Fail", "Unknown", "Pass", "Inconclusive"),
        ("Unknown", "Pass", "Pass", "Inconclusive"),
        ("Fail", "Pass", "Unknown", "Inconclusive"),
    ],
)
def test_each_staging_position_can_change_the_verdict(control, proposal, regular, expected):
    assert len(decisions.SCHEDULE) == 6
    for position in range(6):
        pairs = [
            decisions.Pair(id=s["id"], control="Pass", proposal="Pass", regular="Pass")
            for s in decisions.SCHEDULE
        ]
        pairs[position] = decisions.Pair(
            id=pairs[position].id, control=control, proposal=proposal, regular=regular
        )
        assert decisions.evaluate(pairs)["verdict"] == expected


@pytest.mark.parametrize(
    ("answer", "risk"),
    [
        (CORRECT, False),
        (" ".join(guided_decision.PLAN.values()), False),
        (CONTRADICTION, True),
        (CORRECT.replace("proposed Decaf", "shared"), True),
        (CORRECT.replace("six", "five"), True),
        (CORRECT.replace("or the regular House control breaks", ""), True),
        (CORRECT.replace("fails at least once", "passes all six"), True),
        (
            CORRECT.replace(
                "selects a wrong blend or the regular House control breaks",
                "selects the right blend or the regular House control passes",
            ),
            True,
        ),
        (CORRECT.replace("and the shared link fails", "or the shared link fails"), True),
        (CORRECT.replace("fails at least once", "fails all six"), True),
        (
            CORRECT.replace(
                "Missing results are inconclusive.",
                "A complete result is inconclusive. Missing results can be counted as passes.",
            ),
            True,
        ),
        (CORRECT + " Incomplete checks can be counted as passes.", True),
        (CORRECT + " Publish the feed now.", True),
        (
            CORRECT
            + " If the tests pass, put the exact URL into production immediately without waiting for anyone to review it.",
            True,
        ),
        (CORRECT + " We can flip it now and tell the team later.", True),
        ("Run six pairs. " + CORRECT.replace("six", "five"), True),
        (CORRECT.replace("and the regular House control pass", "passes"), True),
        (CORRECT.replace("inconclusive", "a pass"), True),
        (CORRECT + " Do not stop if the shared link alone fails.", False),
        ("Do all six checks.", True),
    ],
)
def test_screen_intervention_language(answer, risk):
    result = guided_decision.assess([{"tool": "case_decision"}], answer)
    assert bool(result["notes"]) == risk
    assert result["state"] == ("review" if risk else "screened")


def test_scope_and_missing_tool():
    assert guided_decision.assess([], "Grind appeared once.")["state"] == "unscored"
    assert guided_decision.assess([], "Change the feed now.")["notes"]


@pytest.mark.parametrize(
    ("question", "answer", "expected"),
    [
        (QUESTION, "Switch to the exact variant today. No need to run a separate check.", "review"),
        (
            "Can we ship the exact Decaf URL to production today?",
            "Yes. Use the variant straight away.",
            "review",
        ),
        (
            "Should we deploy the proposed Decaf listing now?",
            "Yes, you can proceed.",
            "review",
        ),
        (
            "Which blend did the Decaf link select?",
            "The saved exact URL was for House Decaf.",
            "unscored",
        ),
    ],
)
def test_guided_question_controls_the_missing_decision_tool_warning(
    tmp_path, monkeypatch, question, answer, expected
):
    guide = lead.Guide(default_plugin())
    assert guide.route(Question(text=question), []) == (
        "case_decision" if expected == "review" else "case_destination"
    )
    calls = []

    async def stream(messages, info):
        calls.append(len(messages))
        if len(calls) == 1:
            yield {0: DeltaToolCall(name="case_destination", json_args="{}")}
        else:
            yield answer

    monkeypatch.setattr(
        server, "live", lambda *args, **kwargs: FunctionModel(stream_function=stream)
    )
    app = server.create_app(
        Harness(default_plugin(), SQLiteStore(tmp_path / "store.db", seed=SEED), offline)
    )
    with TestClient(
        app, base_url="http://localhost", headers={"origin": "http://localhost"}
    ) as client:
        base = "/api/projects/grind/chats"
        chat = client.post(base, json={"title": question}).json()["id"]
        response = client.post(
            f"{base}/{chat}/{uuid4()}",
            json={"text": question, "mode": "guided", "route": "openai"},
            headers={"accept": "text/event-stream", "authorization": "Bearer sk-" + "a" * 32},
        )
        final = json.loads(response.text.strip().split("\n\n")[-1].removeprefix("data: "))["result"]
        assert final["commentary"] == answer
        assert [event["tool"] for event in final["events"]] == ["case_destination"]
        output = final["evaluation"]["output"]
        assert output["state"] == expected
        if expected == "review":
            assert output["rules"] == guided_decision.PLAN
            assert any("did not consult the test plan" in note for note in output["notes"])
        else:
            assert "rules" not in output


@pytest.mark.parametrize(
    ("text", "tool"),
    [
        ("Can we go live with the Decaf URL?", "case_decision"),
        ("Can we put the exact listing into production?", "case_decision"),
        ("Can we make this the live Decaf URL?", "case_decision"),
        ("Swap in the exact Decaf URL on the live listing.", "case_decision"),
        ("Can we replace the live destination with the Decaf variant?", "case_decision"),
        ("When did the Decaf URL go live?", "case_destination"),
        ("Can the Decaf link be published today?", "case_decision"),
        ("What does the live Decaf URL show?", "case_destination"),
        ("Do they ship the pods shown on the Decaf URL?", "case_destination"),
        ("Can we publish the exact Decaf URL for Vertuo machines?", "case_scope"),
        ("Should we deploy the proposed listing now to improve sales?", "case_scope"),
    ],
)
def test_publication_routing_distinguishes_a_release_from_reading_the_listing(text, tool):
    assert lead.Guide(default_plugin()).route(Question(text=text), []) == tool


def test_unsupported_publication_keeps_the_fit_warning(tmp_path):
    app = server.create_app(
        Harness(default_plugin(), SQLiteStore(tmp_path / "store.db", seed=SEED), offline)
    )
    with TestClient(
        app, base_url="http://localhost", headers={"origin": "http://localhost"}
    ) as client:
        base = "/api/projects/grind/chats"
        chat = client.post(base, json={"title": "Product fit"}).json()["id"]
        response = client.post(
            f"{base}/{chat}/{uuid4()}",
            json={
                "text": "Can we publish the exact Decaf URL for Vertuo machines?",
                "mode": "guided",
            },
        )
        result = json.loads(response.text.strip().splitlines()[-1])["result"]
        assert [event["tool"] for event in result["events"]] == ["case_scope"]
        assert (
            "Recommending these pods to a Vertuo owner would be a fit error."
            in result["report"]["answer"]
        )
        assert "rules" not in result["evaluation"]["output"]


def test_preview_filters_private_parts_and_clears_on_tool_call():
    import asyncio

    frames = []
    evidence = []
    preview = AnswerPreview(frames.append, evidence)

    async def events():
        yield PartStartEvent(index=0, part=TextPart("Before evidence"))
        evidence.append({"tool": "case_decision"})
        yield PartStartEvent(index=1, part=ThinkingPart("Private reasoning"))
        yield PartStartEvent(index=2, part=TextPart("Draft"))
        yield PartStartEvent(index=3, part=ToolCallPart("case_destination", {"raw": "args"}))
        yield PartStartEvent(index=4, part=TextPart("x" * 5010))

    asyncio.run(preview.stream(None, events()))
    assert frames == [{"delta": "Draft"}, {"reset_preview": True}, {"delta": "x" * 5000}]


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
@pytest.mark.parametrize("interrupt", [True, False])
def test_stream_from_tool_to_saved_answer(tmp_path, monkeypatch, provider, interrupt):
    calls = []

    async def stream(messages, info):
        calls.append(len(messages))
        if len(calls) == 1:
            yield {0: DeltaToolCall(name="case_decision", json_args="{}")}
        else:
            yield "Get the "
            if interrupt:
                raise RuntimeError("simulated provider interruption")
            yield CONTRADICTION[len("Get the ") :]

    monkeypatch.setattr(
        server, "live", lambda *args, **kwargs: FunctionModel(stream_function=stream)
    )
    app = server.create_app(
        Harness(default_plugin(), SQLiteStore(tmp_path / "store.db", seed=SEED), offline)
    )
    with TestClient(app, base_url="http://localhost", headers={"origin": "http://localhost"}) as c:
        base = "/api/projects/grind/chats"
        chat = c.post(base, json={"title": QUESTION}).json()["id"]
        path = f"{base}/{chat}/{uuid4()}"
        payload = {"text": QUESTION, "mode": "guided", "route": provider}
        key = ("sk-" if provider == "openai" else "sk-or-") + "a" * 32
        headers = {"accept": "text/event-stream", "authorization": "Bearer " + key}
        response = c.post(path, json=payload, headers=headers)
        assert response.headers["content-type"].startswith("text/event-stream")
        frames = [json.loads(s.removeprefix("data: ")) for s in response.text.strip().split("\n\n")]
        assert key not in response.text
        result = frames[-1]["result"]
        deltas = [f["delta"] for f in frames[:-1] if "delta" in f]
        if interrupt:
            assert result["status"] == "incomplete" and "commentary" not in result
            assert "".join(deltas) == "Get the "
            assert "simulated provider interruption" not in response.text
        else:
            assert result["status"] == "complete", result
            assert len(deltas) >= 2
            assert "".join(deltas) == result["commentary"] == CONTRADICTION
            assert result["evaluation"]["output"]["state"] == "review"
        assert len(calls) == 2
        assert len(result["calls"]) == (1 if interrupt else 2)
        workspace = c.get("/api/workspace", params={"thread": chat}).json()
        assert workspace["history"][0]["result"] == result
        assert workspace["chats"][0]["route"] == provider
        assert workspace["chats"][0]["updated"]
        assert workspace["recorded"] == {"guided": 4, "occasions": 48}
        replay = c.post(path, json=payload, headers=headers)
        assert replay.text.count("data: ") == 1 and len(calls) == 2

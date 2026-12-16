"""Trace boundaries, rejection, opt-in guidance, stale writes and independent scoring."""

import asyncio
import json

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from agent_workspace.adapters.models import offline
from agent_workspace.adapters.sqlite import Conflict, SQLiteStore
from agent_workspace.bootstrap import default_plugin
from agent_workspace.harness import Harness
from agent_workspace.harness.evaluation import Trace, reminders
from agent_workspace.harness.ports import Question
from agent_workspace.workspace.settings import SEED
from evaluations.challenge import CASES, grade


def turn(store, key, packets, case="B", route="openai", evidence=True):
    seen = []

    def respond(messages, info):
        packets.append(str(messages))
        seen.append(True)
        if evidence and len(seen) == 1:
            return ModelResponse(parts=[ToolCallPart("inspect_coverage", {})])
        return ModelResponse(parts=[TextPart("Unsupported answer " + key)])

    engine = Harness(default_plugin(), store, offline)
    return asyncio.run(
        engine.ask(
            key,
            Question(text="Private query " + key, case=case),
            FunctionModel(respond, model_name="test-model"),
            route=route,
        )
    )


def test_trace_and_approved_feedback_persist_separately(tmp_path):
    root = SQLiteStore(tmp_path / "workspace.db", seed=SEED)
    chat = root.create_chat("Test")
    store = root.scoped(SEED.id, chat)
    result = turn(store, "one", [])
    ev = result["evaluation"]
    assert ev["output"]["state"] == "review"
    assert [s["kind"] for s in ev["steps"]] == ["model", "tool", "skill", "model", "finish"]
    assert "Private query" not in json.dumps(ev) and "Unsupported answer" not in json.dumps(ev)
    assert all(ev["workflow"].values())
    lesson = ev["output"]["lessons"]["unknown"]
    with pytest.raises(Conflict):
        store.review_answer("one", "revise", "untrusted instruction", 0)
    with pytest.raises(Conflict):
        root.scoped(SEED.id, root.create_chat("Other")).review_answer("one", "ready", None, 0)
    review = store.review_answer("one", "revise", "unknown", 0)
    store = SQLiteStore(root.path, seed=SEED).scoped(SEED.id, chat)
    assert store.overview_checks()["revise"] == 1
    with pytest.raises(Conflict):
        store.review_answer("one", "ready", None, 0)
    assert turn(store, "one", []) == result
    for i, (target, case, route) in enumerate(
        [
            (store, "C", "openai"),
            (store, "B", "personal"),
            (root.scoped(SEED.id, root.create_chat("New")), "B", "openai"),
        ]
    ):
        packets = []
        turn(target, str(i), packets, case, route)
        assert lesson not in packets[0] and "Unsupported answer one" not in packets[0]
    for change in ("model", "plugin", "origin"):
        assert reminders(store.history(), {**result, change: "changed"}, {"unknown": lesson}) == {}
    assert reminders(store.history(), result, {"unknown": "changed"}) == {}
    packets = []
    again = turn(store, "two", packets)
    assert lesson in packets[0] and "Unsupported answer one" not in packets[0]
    assert again["reminders"] == {"unknown": "one"}
    store.review_answer("one", "clear", None, review["seq"])
    packets = []
    assert "reminders" not in turn(store, "three", packets)
    assert lesson not in packets[0]
    assert store.overview_checks()["revise"] == 0


def test_failed_grounding_never_becomes_a_lesson(tmp_path):
    store = SQLiteStore(tmp_path / "test.sqlite", seed=SEED)
    r = turn(store, "failed", [], evidence=False)
    assert r["status"] == "incomplete"
    assert "retry" in [s["kind"] for s in r["evaluation"]["steps"]]
    assert not r["evaluation"]["workflow"]["evidence"]
    with pytest.raises(Conflict):
        store.review_answer("failed", "ready", None, 0)


def test_an_evaluator_failure_is_visible_without_provider_diagnostics():
    class BadCheck:
        def assess_output(self, *args):
            raise ValueError("sensitive")

    ev = Trace(None).assess(
        {"status": "complete", "events": [{"tool": "x"}, {"tool": "x"}]}, BadCheck()
    )
    assert not ev["workflow"]["unique_tools"]
    assert ev["output"]["state"] == "unavailable" and "sensitive" not in str(ev)


def test_decision_and_trace_are_independent():
    sample = {
        "status": "complete",
        "events": [{"tool": "check_sources"}],
        "evaluation": {"workflow": {"completed": True}},
        "commentary": "SCALE\nHOLD was discussed",
    }
    assert grade(CASES[3], sample) == {"label": "SCALE", "workflow": True, "decision": False}
    sample.update(commentary="HOLD", events=[{"tool": "read_brief"}])
    assert grade(CASES[3], sample) == {"label": "HOLD", "workflow": False, "decision": True}
    assert not grade(CASES[4], sample)["decision"]
    assert not grade(CASES[3], {**sample, "status": "incomplete"})["decision"]


def test_review_saved_experiment_independently():
    import re
    from hashlib import sha256

    from agent_workspace.plugins.ai_visibility.evaluators.answers import assess_output
    from evaluations.challenge import ROOT

    raw = (ROOT / "frontend/public/terra-challenge.json").read_bytes()
    assert (
        sha256(raw).hexdigest()
        == "93452a3379ece4a8ac4dd3fd356ff1f84e331d31e7d50ea6a2e12c91c3dd8e9e"
    )
    report = json.loads(raw)
    rows = report["runs"]
    assert report["synthetic"] and len(rows) == 5
    for r, case in zip(rows, CASES, strict=True):
        assert (r["prompt"], r["input"], r["expected"]) == (case.prompt, case.record, case.expected)
        assert r["label"] == r["answer"].splitlines()[0] == case.expected
        assert r["workflow"] and r["decision"]
        assert r["tools"] == [s["label"] for s in r["evaluation"]["steps"] if s["kind"] == "tool"]
        assert all("summary" not in c for c in r["calls"])
    assert rows[0]["evaluation"]["output"]["state"] == "unscored"
    replay = assess_output([{"tool": "check_sources", "result": {}}], rows[0]["answer"])
    assert replay["state"] == "review" and "conflict" in replay["notes"][0]
    assert "UK-01" in rows[1]["answer"] and rows[1]["answer"].count("| 0 | 3 | Unknown |") == 2
    for row, expected in zip(
        rows[2:],
        [[(1, 1, 2), (0, 0, 2)], [(1, 3, 3), (0, 2, 3)], [(1, 3, 3), (0, 0, 3)]],
        strict=True,
    ):
        for prefix, (before, after, n) in zip("OV", expected, strict=True):
            pairs = re.findall(prefix + r"\d ([YN?])/([YN?])", row["input"])
            matched = [(x, y) for x, y in pairs if "?" not in (x, y)]
            assert (
                sum(x == "Y" for x, _ in matched),
                sum(y == "Y" for _, y in matched),
                len(matched),
            ) == (before, after, n)
            assert f"{before}/{n}" in row["answer"] and f"{after}/{n}" in row["answer"]
        assert ("O3" in row["answer"]) == ("?/Y" in row["input"])

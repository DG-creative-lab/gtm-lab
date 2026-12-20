"""Reusable knowledge must follow the selected campaign, never the SKU alone."""

import asyncio
import json

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.knowledge_score import read, score
from evaluations.knowledge_trial import OFFLINE, GuardedModel, ask, exclusions, record, scenarios
from gtm_lab.adapters.sqlite import Conflict
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness.ports import Question
from gtm_lab.knowledge_base.library import Selection


def test_offline_agent_after_library_revision(tmp_path):
    views = scenarios(tmp_path)
    responses = {}
    for name, text in OFFLINE.items():
        view = views[name]
        context = load_plugin(view).context(Question(text=text))
        result = asyncio.run(ask(view, text))
        assert result["status"] == "complete"
        visible = json.dumps([context, result], ensure_ascii=False).casefold()
        assert not any(marker.casefold() in visible for marker in exclusions(name)), name
        responses[name] = record(result)
    assert responses["original"] == responses["repeat"]
    for key, version, threshold in (("original", 1, "£40"), ("revised", 2, "£60")):
        row = responses[key]
        assert row["skills"] == ["representation_analysis"] and row["tools"] == ["check_sources"]
        assert all(
            t in row["answer"]
            for t in ("Rillforge", "C-17", f"version {version}", "£46", threshold)
        )
    assert "Workspace knowledge" not in responses["unselected"]["answer"]
    assert "differs on item, market" in responses["scope"]["answer"]
    assert responses["scope"]["skills"] == ["research_scope"]
    assert responses["other"]["skills"] == ["digital_coverage"]
    assert responses["other"]["references"] == ["discover_sources", "verify_coverage"]
    assert "No matching pages have been reviewed" in responses["other"]["answer"]
    assert responses["discovery"]["references"] == ["discover_sources"]
    assert "https://harbour.example/delta" in responses["discovery"]["answer"]
    assert "0 candidate pages" in responses["discovery"]["answer"]


def test_foreign_product_reference_fails_even_with_same_sku(tmp_path):
    views = scenarios(tmp_path)
    for a, b in (("other", "original"), ("revised", "other")):
        ref = views[a].brands()[0]
        with pytest.raises(Conflict):
            views[b].select_product(Selection(id=ref["id"], version=ref["version"], sku="C-17"))


def test_live_record_and_mutated_receipts():
    rows = read()
    assert all(all(checks.values()) for checks in score(rows).values())
    for index, edit in (
        (0, {"answer": rows[2]["answer"]}),
        (1, {"answer": "YES, in stock"}),
        (1, {"references": []}),
        (1, {"tools": ["check_sources"]}),
        (2, {"skills": []}),
        (2, {"answer": rows[2]["answer"].replace("**£4**", "**£9**")}),
        (2, {"answer": rows[2]["answer"] + " Briarwake"}),
    ):
        altered = rows.copy()
        altered[index] = altered[index] | edit
        assert not all(score(altered)[rows[index]["case"]].values())
    for invalid in (rows[:2], [rows[0], rows[0], rows[2]], [r | {"requests": 5} for r in rows]):
        with pytest.raises(ValueError):
            score(invalid)


def test_model_guard_before_dispatch(tmp_path):
    calls = []

    def choose(messages, info):
        calls.append(str(messages))
        if len(calls) == 1:
            return ModelResponse(parts=[ToolCallPart("check_sources", {})])
        return ModelResponse(parts=[TextPart("Done")])

    view = scenarios(tmp_path)["original"]
    model = GuardedModel(FunctionModel(choose))
    model.scenario = "other"
    assert asyncio.run(ask(view, OFFLINE["original"], model))["status"] == "incomplete"
    assert not calls and model.blocked == 1
    model.scenario = "original"
    model.sent = 11
    assert asyncio.run(ask(view, OFFLINE["original"], model))["status"] == "incomplete"
    assert len(calls) == 1 and model.sent == 12 and model.blocked == 2

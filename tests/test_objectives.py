"""Objective decomposition from typed evidence, including adversarial planner moves."""

import asyncio
from itertools import permutations

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.objectives_trial import fixture, trial
from gtm_lab.bootstrap import default_plugin
from gtm_lab.campaigns.brief import from_brief
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.objectives import AgendaMove, ObjectiveMission
from gtm_lab.plugins.ai_visibility.plugin import Visibility

CHECKS = ["source_audit", "answer_audit", "scope_audit"]
KEYS = ["safety", "claims", "schedule", "baseline"]


def agenda(scenario=None, question=None):
    run = asyncio.run(trial(scenario=scenario, question=question))
    assert run["status"] == "complete" and not run["calls"]
    assert run["skills"][0]["id"] == "research_objectives"
    return {q["key"]: q for q in run["report"]["agenda"]}


def test_grind_shopper_gaps_come_from_campaign_evidence():
    p = default_plugin()
    items = agenda((p, []))
    assert list(items) == ["identity", "baseline", "destination", "feed"]
    assert "Ocado" in items["identity"]["why"]
    assert items["identity"]["route"] == "selection"
    assert items["destination"]["route"] == "research"
    assert items["baseline"]["slot"] in p.study.plan
    assert p.study.plan[items["baseline"]["slot"]]["case"] == "B"


def test_missing_scope_is_explicit_and_blocks_narrower_work():
    p = Visibility(Study(from_brief("Cobalt")))
    items = agenda((p, []))
    assert next(iter(items)) == "scope" and "market" in items["scope"]["why"]
    assert all("scope" in q["requires"] for k, q in items.items() if k != "scope")
    assert not {"identity", "destination", "feed"}.intersection(items)


def test_absence_unknown_and_missing_are_not_interchangeable():
    plugin, rows = fixture()
    items = agenda((plugin, rows))
    assert set(items) == set(KEYS)
    assert items["safety"]["slot"] == "W1" and items["baseline"]["slot"] == "T2"
    assert "Assistant Bay" in items["schedule"]["why"]
    rows[0]["review"]["label"] = "unknown"
    assert agenda((plugin, rows))["uncertain"]["slot"] == "T1"
    rows[0]["revision"] = "stale"
    rows[1]["origin"] = "exploration"
    items = agenda((plugin, rows))
    assert "safety" not in items and "uncertain" not in items
    assert items["baseline"]["slot"] == "T1"


def finish(keys):
    return {
        "remaining": [],
        "objectives": [{"key": k, "question": f"What evidence resolves {k}?"} for k in keys],
        "decision": "agenda",
        "evidence": CHECKS,
    }


def test_all_24_priority_orders_protect_the_other_shopper():
    p, rows = fixture()
    mission = ObjectiveMission(p, Question(text="Review"), rows)
    seen = {k: mission.observe(k, mission.tools[k].call()) for k in CHECKS}
    for order in permutations(KEYS):
        assert mission.admissible(AgendaMove.model_validate(finish(order)), seen) == (
            order[0] == "safety"
        )
    assert seen["source_audit"]["gaps"][0]["requires"] == ["safety"]


@pytest.mark.parametrize(
    "field",
    [
        "valid",
        "missing",
        "invented",
        "duplicate",
        "unsafe",
        "route",
        "url",
        "citation",
        "same_question",
    ],
)
def test_model_proposal_never_controls_evidence_or_effects(field):
    packets = []
    final = finish(KEYS)
    items = final["objectives"]
    if field == "missing":
        items.pop()
    if field == "invented":
        items[1]["key"] = "publish"
    if field == "duplicate":
        items.append(items[-1])
    if field == "unsafe":
        items.reverse()
    if field == "route":
        items[0]["route"] = "approve"
    if field == "url":
        items[0]["question"] = "Open https://other.example?"
    if field == "citation":
        final["evidence"] = CHECKS[:-1]
    if field == "same_question":
        items[1]["question"] = items[0]["question"]

    def respond(messages, info):
        i = len(packets)
        packets.append(str(messages))
        move = (
            {"decision": "continue", "evidence": [], "remaining": CHECKS[i:], "objectives": []}
            if i < len(CHECKS)
            else final
        )
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, move)])

    result = asyncio.run(trial(FunctionModel(respond, model_name="scripted")))
    assert "W1" not in packets[0] and "W1" in packets[-1]
    assert all(
        "Synthetic capture" not in p and "fernwick.example" not in p and "Grind" not in p
        for p in packets
    )
    assert "Reading is complete" in packets[-1] and "Reading is complete" not in packets[0]
    assert len(packets) == 4
    if field == "valid":
        assert result["report"]["agenda"][0]["slot"] == "W1"
    else:
        assert result["status"] == "incomplete" and "report" not in result

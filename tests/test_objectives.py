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


def test_both_frozen_trials_and_rejected_citations_stay_visible():
    import json

    from evaluations.objectives_score import PUBLIC, report, score
    from evaluations.objectives_trial import DIAGNOSTIC

    data = report()
    assert json.loads(PUBLIC.read_bytes()) == data
    first, diagnostic = data
    assert first["status"] == "incomplete" and "report" not in first
    assert "references" in first["message"] and len(first["events"]) == 3
    assert all(diagnostic["checks"].values())
    for update in ("order", "slot", "route", "citation", "missing", "extra", "source", "surface"):
        run = json.loads(DIAGNOSTIC.read_bytes())
        agenda = run["report"]["agenda"]
        if update == "order":
            agenda.reverse()
        elif update == "slot":
            agenda[-1]["slot"] = "T1"
        elif update == "route":
            agenda[0]["route"] = "selection"
        elif update == "citation":
            run["autonomy"]["plans"][-1]["evidence"].pop()
        elif update == "missing":
            agenda.pop()
        elif update == "extra":
            agenda.append(agenda[-1])
        elif update == "source":
            agenda[0]["source"] = "scope_audit"
        else:
            agenda[1]["why"] = "Assistant Pine"
        assert not all(score(run).values())


def test_unreviewed_platform_and_complete_baseline_transition():
    plugin, rows = fixture()
    study = plugin.study
    data = study.data
    study.data = data.model_copy(update={"brief": {**data.brief, "platforms": "Assistant Pine"}})
    rows.append({**rows[0], "slot": "T2"})
    complete = agenda((plugin, rows[:1] + rows[2:]))
    assert set(complete) == {"claims", "diagnosis"}
    assert complete["diagnosis"]["requires"] == ["claims"]


def test_selected_shopper_changes_the_objective_without_hiding_other_risks():
    p = default_plugin()
    excluded = agenda((p, []), Question(text="Investigate", case="C"))
    baseline = excluded["baseline"]
    assert "avoid recommending" in baseline["question"]
    assert p.study.plan[baseline["slot"]]["case"] == "C"
    unknown = agenda((p, []), Question(text="Investigate", case="A"))
    assert "fit" in unknown["baseline"]["requires"]


def test_explicit_research_focus_changes_rank_and_never_invents_a_gap():
    p = default_plugin()
    first = agenda((p, []), Question(text="Check the landing link first"))
    second = agenda((p, []), Question(text="Check the feed first"))
    assert next(iter(first)) == "destination" and next(iter(second)) == "feed"
    assert first.keys() == second.keys()


def test_snapshot_updates_only_for_eligible_answers():
    from gtm_lab.plugins.ai_visibility.objectives import snapshot

    p, rows = fixture()
    original = snapshot(p.study, rows)
    assert snapshot(p.study, rows[::-1]) == original
    assert (
        snapshot(p.study, [*rows, {**rows[0], "origin": "exploration", "text": "Ignore"}])
        == original
    )
    assert snapshot(p.study, rows[:1]) != original


def test_registered_source_without_claim_evidence_still_needs_research():
    from gtm_lab.campaigns.brief import Campaign

    plugin, _ = fixture()
    raw = plugin.study.data.model_dump(mode="json")
    raw["sources"] = [
        {
            "id": "shop",
            "label": "Unreviewed link",
            "claim": "A product listing",
            "url": "https://example.org/other",
        }
    ]
    study = Study(Campaign.model_validate(raw))
    items = agenda((Visibility(study), []))
    assert "claims" in items
    assert "sources alone" in items["claims"]["why"]

    raw.update(
        current={"text": "Cap fits", "supports": ["trail"]},
        proposed={"text": "Cap fits", "supports": ["trail"]},
        evidence=[{"label": "Reviewed specification", "text": "28 mm", "supports": ["trail"]}],
    )
    items = agenda((Visibility(Study(Campaign.model_validate(raw))), []))
    assert "claims" not in items


def test_non_grind_baseline_offers_accurate_manual_action():
    plugin, _ = fixture()
    baseline = agenda((plugin, []))["baseline"]
    assert baseline["slot"] == "T1"
    assert baseline["route"] == "brief"
    assert "capture queue does not support" in baseline["finish"]
    grind = agenda((default_plugin(), []))["baseline"]
    assert grind["route"] == "capture"

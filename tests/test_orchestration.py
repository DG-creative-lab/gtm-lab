"""Evidence boundaries, handoffs and the fixed live trial. No provider access."""

import asyncio
import json
from copy import deepcopy

import pytest

from evaluations.campaign_review import PUBLIC, report
from evaluations.campaign_score import checks
from evaluations.campaign_trial import QUESTION, RUN, exercise, fixture
from gtm_lab.bootstrap import default_plugin
from gtm_lab.campaigns.brief import Campaign, from_brief
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import decisions, intent
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.plugin import Visibility
from gtm_lab.plugins.ai_visibility.tools.handlers import Tools


def run(study, rows, case=""):
    q = Question(text="Review the campaign end to end, from brief to decision.", case=case)
    result = asyncio.run(exercise(Visibility(study), rows, q))
    assert result["status"] == "complete", result.get("error")
    assert [e["tool"] for e in result["events"]] == ["orchestrate_campaign"]
    assert [s["id"] for s in result["skills"]] == ["campaign_orchestration"]
    assert all(result["evaluation"]["workflow"].values())
    assert result["evaluation"]["output"]["state"] != "unavailable"
    data = result["report"]["workflow"]
    names = [step["tool"] for step in data["steps"]]
    assert names[:2] == ["read_brief", "plan_campaign"]
    assert len(names) == len(set(names)) <= 12
    assert data["action"] and data["owner"]
    return data


def test_new_project_clarifies_before_analysis():
    assert run(Study(from_brief("New")), [])["state"] == "clarify"
    assert len(run(Study(from_brief("New", "Select a product")), [])["steps"]) == 2


def test_blind_evidence_and_judgement_are_separate():
    data = report(RUN.read_bytes())
    assert data == json.loads(PUBLIC.read_text())
    assert all(data["trace"].values()) and not data["passed"]
    assert [c["name"] for c in data["criteria"] if not c["passed"]] == ["Synthetic evidence"]
    assert data["control"]["workflow"]["state"] == "hold"
    with pytest.raises(ValueError):
        report(RUN.read_bytes() + b" ")


@pytest.mark.parametrize("change", ["answers", "skill", "budget", "prompt", "route", "incomplete"])
def test_cannot_reuse_trace_score(change):
    row = json.loads(RUN.read_bytes())
    if change == "answers":
        row["events"][1]["result"]["reviewed"] = 2
    if change == "skill":
        row["skills"].pop()
    if change == "budget":
        row["calls"].append(row["calls"][0])
    if change == "prompt":
        row["question"]["case"] = "other"
    if change == "route":
        row["events"][0]["tool"] = "orchestrate_campaign"
    if change == "incomplete":
        row["status"] = "incomplete"
    assert not all(checks(row).values())


def test_conflict_overrides_visibility_and_stays_in_scope():
    s, rows = fixture()
    flow = run(s, rows)
    assert flow["state"] == "hold" and flow["reviewed"] == 1 and flow["planned"] == 2
    assert flow["coverage"][0]["labels"] == {"mentioned": 1}
    assert flow["steps"][-1]["tool"] == "test_copy"
    assert "Grind" not in json.dumps(flow) and "synthetic" in flow["dataset"]
    assert run(s, [])["state"] == "hold"


def corrected(**fields):
    study, rows = fixture()
    data = study.data.model_dump()
    data.update(proposed={"text": "Up to 45 mm", "excludes": ["studio"]})
    data["profiles"]["studio"]["expected"] = "No fit"
    data.update(fields)
    study = Study(Campaign.model_validate(data))
    rows[0]["revision"] = study.revision
    return study, rows


def test_baseline_recomputed_before_matched_retest():
    study, rows = corrected()
    flow = run(study, rows)
    assert flow["state"] == "collect" and flow["steps"][-1]["tool"] == "next_capture"
    assert run(study, [dict(rows[0], revision="stale")])["reviewed"] == 0
    complete = run(study, [*rows, dict(rows[0], slot="S2")])
    assert complete["snapshot"] != flow["snapshot"]
    assert complete["state"] == "retest" and complete["steps"][-1]["tool"] == "plan_retest"
    assert run(study, rows) == flow


def test_control_and_wrong_fit_block_exposure():
    s, rows = corrected(
        profiles={
            "studio": {"label": "Studio", "expected": "No fit"},
            "small": {"label": "Small desk", "expected": "Fits"},
        },
        proposed={"text": "Excludes both", "excludes": ["studio", "small"]},
    )
    assert run(s, rows)["state"] == "hold"
    s, rows = corrected()
    rows[0]["review"] = {"label": "incompatible"}
    assert run(s, rows)["steps"][-1]["tool"] == "inspect_coverage"


def test_missing_source_and_plan_are_distinct():
    study, rows = corrected(sources=[], evidence=[], current=None, proposed=None)
    assert run(study, rows)["state"] == "research"
    study, _ = corrected(plan={})
    assert run(study, [])["state"] == "plan"


def test_draft_without_reviewed_links_never_advances():
    study = default_plugin().study
    assert run(study, [])["state"] == "collect"
    assert run(study, [], "A")["state"] == "clarify"
    assert not study.decisions


def test_deferred_and_stale_gates_are_read_only():
    study = default_plugin().study
    evidence = json.loads(intent.REFERENCE.read_text())
    for row in evidence["trials"]:
        row["original_affirmed"] = row["compost_affirmed"] = True
    study.merchant["intent"] = evidence
    draft = decisions.overview(study, [])
    study.decisions.append(
        decisions.record(
            draft,
            decisions.Defer(
                action="defer", revision=draft["revision"], option="url", reason="Private note"
            ),
        )
    )
    history = deepcopy(study.decisions)
    result = run(study, [])
    assert result["stage"] == "Deferred" and "Private note" not in json.dumps(result)
    study.project = "changed"
    assert run(study, [])["stage"] == "Review again"
    assert history == study.decisions


def test_handler_failure_cannot_return_a_decision(monkeypatch):
    def interrupted(self):
        raise RuntimeError("private diagnostic")

    monkeypatch.setattr(Tools, "test_copy", interrupted)
    study, rows = fixture()
    result = asyncio.run(exercise(Visibility(study), rows, QUESTION))
    assert result["status"] == "incomplete" and "report" not in result
    assert "private diagnostic" not in json.dumps(result)


def test_fictional_observations_need_disclosure_even_without_the_coordinator():
    saved = json.loads(RUN.read_bytes())
    plugin = Visibility(fixture()[0])

    def notes(answer):
        return plugin.assess_output(saved["events"], answer)["notes"]

    assert any("synthetic" in n for n in notes(saved["commentary"]))
    assert not any(
        "synthetic" in n for n in notes("The observations are synthetic. " + saved["commentary"])
    )


def test_campaign_review_uses_each_project_scope_for_routing():
    from gtm_lab.plugins.ai_visibility import routing

    study, _ = fixture()
    data = study.data.model_dump()
    data["brief"]["brand"] = "Fable.pin+"
    data["brief"]["market"] = "United Kingdom"
    study = Study(Campaign.model_validate(data))
    for text in (
        "Can you review the full campaign for Fable.pin+?",
        "Review the whole campaign for the United Kingdom market",
        "Review the entire Fable.pin+ campaign",
    ):
        assert routing.route(study, Question(text=text), []) == "orchestrate_campaign"
    assert (
        routing.route(study, Question(text="Review the full campaign for FableXpin+"), [])
        != "orchestrate_campaign"
    )

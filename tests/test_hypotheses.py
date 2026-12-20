"""Synthetic reviewed answers plus the sealed public reasoning exercise, offline only."""

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from evaluations import hypothesis_review as review
from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import competitors, hypotheses, protocols, routing
from gtm_lab.plugins.ai_visibility.collection import tasks
from gtm_lab.plugins.ai_visibility.discovery import Page
from gtm_lab.plugins.ai_visibility.merchant_pages import HOUSE, TASTER, TORRIE
from gtm_lab.plugins.ai_visibility.query_plans import SEARCHES


@pytest.fixture
def campaign():
    s = default_plugin().study
    variants = [
        {"sku": "PODTRIAL-D", "blend": "House decaf"},
        {"sku": "DARK", "blend": "Dark decaf"},
    ]
    offers = [
        {**v, "selector": n, "pack": 10, "price": "£4.75", "availability": "In stock"}
        for v, n in zip(variants, ["40922412449849", "200"], strict=True)
    ]
    p = Page(
        url=TASTER,
        label="Grind",
        origin="Fixture",
        finding={
            "kind": "Brand",
            "match": "Named blend",
            "pack": 10,
            "availability": "Order option",
            "note": "Fixture only",
            "checked": "2026-12-16",
            "price": "£4.75",
            "one_off": True,
            "one_off_price": "£4.75",
            "variants": variants,
        },
        check={"at": "2026-12-16", "status": "Checked", "digest": "a" * 64, "offers": offers},
    )
    s.board = s.board.model_copy(update={"pages": [p]})
    rows = []
    for arm, prompt in SEARCHES.items():
        key, task = next(
            (k, t)
            for k, t in tasks(s).items()
            if t["surface"] == "ChatGPT Search" and t["prompt"] == prompt
        )
        plain = arm == "original"
        m = {
            "role": "Recommended",
            "quote": "Torrié Decaf 10 pods",
            "link": TORRIE,
            "rank": 1,
            "pick": True,
            "result": {"state": "Outside catalogue"},
        }
        other = {
            **m,
            "quote": "Grind House Decaf 10 pods",
            "rank": 2,
            "link": TASTER,
            "pick": False,
        }
        rows.append(
            {
                **task,
                "task": key,
                "slot": "field:" + key,
                "catalogue": s.board.stamp,
                "origin": "exploration",
                "revision": s.revision,
                "observed_at": "2026-12-16T11:00:00Z",
                "text": "Torrié – best match. I like the buy once option.\nPRIVATE MARKER"
                if not plain
                else "",
                "review": {"label": "absent" if plain else "unknown"},
                "matches": [m] if plain else [m, other],
            }
        )
    return s, rows


def plans(s, rows):
    return competitors.intelligence(s, rows)["tests"]


def test_four_distinct_outcomes_and_scope(campaign):
    s, rows = campaign
    saved = deepcopy(rows)
    result = plans(s, rows)
    assert [r["kind"] for r in result] == ["landing", "catalogue", "visibility", "terms"]
    assert [r["priority"] for r in result] == [1, 2, 3, 4]
    assert (
        len(result[2]["tasks"]) == 2
        and result[0]["control"] == TASTER
        and result[0]["variant"] == HOUSE
    )
    assert all(
        all(t[k] for k in ("why", "rival", "guard", "metric", "stop", "reconsider", "confidence"))
        for t in result
    )
    assert "before any click" in result[0]["metric"] and "including absences" in result[2]["metric"]
    assert "PRIVATE MARKER" not in json.dumps(competitors.report(s, rows, ideas=True))
    assert plans(s, rows[::-1]) == result and rows == saved
    assert plans(s, []) == []


def test_removed_or_resolved_evidence_reorders_tests(campaign):
    s, rows = campaign
    s.merchant["browser"].update(grind="House Decaf", variant="House Decaf")
    result = plans(s, rows)
    assert result[0]["kind"] == "catalogue" and result[-1]["kind"] == "landing"
    s.merchant["protocol"] = protocols.snapshot(s.merchant)
    s.merchant["protocol"]["checks"]["selected"]["variant_url"] = HOUSE
    assert [t["kind"] for t in plans(s, rows)] == ["visibility", "terms", "landing"]
    assert plans(s, rows[1:])[0]["kind"] == "terms"


@pytest.mark.parametrize(
    "mutation",
    [
        "sponsored",
        "absent",
        "stale",
        "prompt",
        "wrong_surface",
        "ambiguous",
        "different_pack",
        "selector",
    ],
)
def test_only_supported_destinations(campaign, mutation):
    s, rows = campaign
    r = rows[1]
    line = r["matches"][-1]
    if mutation == "sponsored":
        line.update(role="Sponsored", rank=None)
    if mutation == "absent":
        r["matches"].pop()
    if mutation == "stale":
        r["revision"] = "old"
    if mutation == "prompt":
        r["prompt"] += "changed"
    if mutation == "wrong_surface":
        r["surface"] = "ChatGPT Dots"
    if mutation == "ambiguous":
        line["quote"] = "Grind House Decaf and Dark Decaf 10 pods"
    if mutation == "different_pack":
        line["quote"] = "Grind House Decaf 30 pods"
    if mutation == "selector":
        line["link"] = HOUSE
    assert not {"catalogue", "landing"} & {t["kind"] for t in plans(s, rows)}


@pytest.mark.parametrize("label", ["unknown", "mentioned", "excluded"])
def test_absence_requires_review(campaign, label):
    s, rows = campaign
    rows[0]["review"]["label"] = label
    assert "visibility" not in {t["kind"] for t in plans(s, rows)}


def test_duplicate_observation_cannot_manufacture_replication(campaign):
    s, rows = campaign
    results = plans(s, rows + [deepcopy(rows[1])])
    assert "visibility" not in {t["kind"] for t in results}
    assert len([t for t in results if t["kind"] == "landing"]) == 1


def test_feed_comparison_changes_advice(campaign):
    s, rows = campaign
    feed = {"checked": "old", "issues": []}
    s.merchant["feeds"]["grind"] = feed
    assert "Reimport" in plans(s, rows)[0]["followup"]
    feed["checked"] = s.merchant["checked"]
    assert "already points" in plans(s, rows)[0]["followup"]
    feed["issues"] = ["Shared link omits House Decaf"]
    assert "merchant approval" in plans(s, rows)[0]["followup"]
    feed["issues"].append("SKU differs")
    assert "Resolve export" in hypotheses.feed_gate(s.merchant)


@pytest.mark.parametrize(
    "question",
    [
        "Which UCP hypothesis should we test first?",
        "What should we test next?",
        "Prioritise the experiments",
        "Rank our tests",
        "Which tests should we run first?",
        "Which hypothesis about the retrieval replay should we test first?",
        "Which testable hypotheses follow from the reviewed product links and purchase terms?",
        "Rank the hypotheses for the UCP catalogue",
    ],
)
def test_routing(question):
    assert (
        routing.route(default_plugin().study, SimpleNamespace(text=question), [])
        == "propose_hypotheses"
    )


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What hypothesis explains the retrieval replay?", "simulate_retrieval"),
        ("Which hypothesis explains the UCP catalogue search?", "inspect_commerce_protocols"),
        ("Which tests first for the merchant feed?", "inspect_merchant_readiness"),
        ("Which hypothesis about merchant feeds is supported?", "inspect_merchant_readiness"),
        ("What is the hypothesis behind the retrieval replay test?", "simulate_retrieval"),
        ("Explain the first hypothesis in the retrieval replay.", "simulate_retrieval"),
        ("Which hypothesis did the UCP search experiment test?", "inspect_commerce_protocols"),
        ("What supported hypothesis does the UCP search show?", "inspect_commerce_protocols"),
        ("Which hypotheses did the candidate coverage experiment support?", "discover_candidates"),
        ("What should we test about the clearer wording?", "check_sources"),
        ("What should we test next for the shopper copy?", "inspect_coverage"),
    ],
)
def test_hypothesis_routing_preserves_other_workflows(question, expected):
    assert routing.route(default_plugin().study, SimpleNamespace(text=question), []) == expected


def test_trace_and_independent_review():
    data = review.dashboard()
    assert data == json.loads(review.DEST.read_text())
    assert data["landingPositions"] == [1] and data["requests"] == 2
    assert "fresh" in data["ideas"][0]["comparison"]
    assert "session" in data["ideas"][0]["rival"]


@pytest.mark.parametrize("mutation", ["citation", "case", "budget", "skill", "empty"])
def test_bad_trace(mutation):
    r = json.loads((review.ROOT / "evaluations/hypothesis_run.json").read_text())
    if mutation == "citation":
        r["plan"]["ideas"][0]["evidence"].append("ZZ")
    if mutation in ("case", "skill"):
        r[mutation] = "different"
    if mutation == "budget":
        r["calls"] *= 2
    if mutation == "empty":
        r["reads"] = []
    with pytest.raises(ValueError):
        review.audit(r)


def test_campaign_review_links_the_supported_task_to_staging(campaign):
    from gtm_lab.harness.ports import Question
    from gtm_lab.plugins.ai_visibility import intent
    from gtm_lab.plugins.ai_visibility.tools.handlers import Tools

    study, rows = campaign
    evidence = json.loads(intent.REFERENCE.read_text())
    for row in evidence["trials"]:
        row["original_affirmed"] = row["compost_affirmed"] = True
    study.merchant["intent"] = evidence
    saved = deepcopy(rows)
    question = Question(text="Review the campaign end to end")
    flow = Tools(study, question, rows).orchestrate_campaign()["workflow"]
    assert flow["stage"] == "Draft" and flow["state"] == "review"
    assert flow["hypothesis"]["tasks"] == [rows[1]["task"]]
    assert flow["reviewed"] == 0 and flow["baseline_task"]["slot"]
    assert "PRIVATE MARKER" not in json.dumps(flow)
    assert [s["tool"] for s in flow["steps"]][-4:] == [
        "inspect_merchant_readiness",
        "simulate_interventions",
        "review_campaign_decision",
        "next_capture",
    ]
    assert rows == saved and not study.decisions
    rows[1]["revision"] = "stale"
    rerun = Tools(study, question, rows).orchestrate_campaign()["workflow"]
    assert "stage" not in rerun and rerun["snapshot"] != flow["snapshot"]


def test_orchestration_links_the_qualifying_record_when_task_is_reused(campaign):
    from gtm_lab.harness.ports import Question
    from gtm_lab.plugins.ai_visibility.tools.handlers import Tools

    study, rows = campaign
    other = deepcopy(rows[1])
    other.update(slot="field:unrelated", observed_at="2026-12-17T11:00:00Z")
    other["matches"] = [other["matches"][0]]
    flow = Tools(study, Question(text="Review the campaign end to end"), [*rows, other])
    result = flow.orchestrate_campaign()["workflow"]
    assert result["hypothesis"]["records"] == [{"task": rows[1]["task"], "slot": rows[1]["slot"]}]


def test_autonomous_hypothesis_keeps_only_qualifying_record(campaign):
    from gtm_lab.harness.ports import Question
    from gtm_lab.plugins.ai_visibility.autonomous import CampaignMission
    from gtm_lab.plugins.ai_visibility.plugin import Visibility

    study, rows = campaign
    other = deepcopy(rows[1])
    other.update(slot="field:unrelated", observed_at="2026-12-17T11:00:00Z")
    other["matches"] = [other["matches"][0]]
    mission = CampaignMission(Visibility(study), Question(text="Review", case="B"), [*rows, other])
    raw = mission.tools["propose_hypotheses"].call()
    leading = mission.observe("propose_hypotheses", raw)["leading"]
    assert leading["records"] == [{"task": rows[1]["task"], "slot": rows[1]["slot"]}]

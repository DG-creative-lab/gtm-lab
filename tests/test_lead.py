"""The case must remain portable, verifiable and separate from campaign counts."""

import json
from urllib.parse import urlparse

import pytest

from evaluations.objectives_trial import fixture
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import lead, uk_scan


def test_shortlists_and_source_chain(monkeypatch):
    monkeypatch.setattr(uk_scan, "_read_html", lambda url: pytest.fail("Unexpected network"))
    data = lead.overview(default_plugin().study, [], "B", include_example=True)
    sample = data["example"]
    assert sample["protocol"].startswith("Fresh signed-out")
    rows = sample["questions"]
    assert [(r["pair"], r["home"]) for r in rows] == [(1, False), (1, True), (2, True), (2, False)]
    assert all(len(r["products"]) == 3 and "UK" in r["prompt"] for r in rows)
    assert all(urlparse(p["url"]).scheme == "https" for r in rows for p in r["products"])
    matches = [
        (r["pair"], r["home"], i, p["url"])
        for r in rows
        for i, p in enumerate(r["products"], 1)
        if p["target"]
    ]
    shared, variant = sample["links"]
    assert matches == [(1, True, 2, shared["url"])]
    assert shared["target"] == "regular" and variant["target"] == "decaf"
    assert variant["url"].startswith(shared["url"] + "?variant=")
    assert "No export supplied" in sample["feed"]
    assert "403" in sample["retailer"]
    assert "predictions" not in json.dumps(data)
    flow = data["review"]["workflow"]
    assert flow["state"] == "collect" and flow["reviewed"] == 0 and flow["planned"] == 6


@pytest.mark.parametrize("name", ["CARDS", "WAVE", "TRACE"])
def test_invalid_example_cannot_become_a_project_result(monkeypatch, name):
    monkeypatch.setattr(lead, name, "altered")
    data = lead.overview(default_plugin().study, [], "C", include_example=True)
    assert data["example"] is None and data["warning"]
    assert data["review"]["workflow"]["shopper"] == "Vertuo"


def test_unrelated_campaign_preserves_safety_hold():
    plugin, rows = fixture()
    data = lead.overview(plugin.study, rows, "", include_example=True)
    assert not data["example"] and "Grind" not in json.dumps(data)
    assert data["review"]["workflow"]["state"] == "hold"


@pytest.mark.parametrize(
    ("text", "method"),
    [
        ("Does home composting explain Grind’s shortlist appearance?", "shortlists"),
        ("Are we visible 25% of the time?", "shortlists"),
        ("Did the shopper end up with caffeinated coffee?", "destination"),
        ("Did the Grind link select the right blend for the shopper?", "destination"),
        ("Who should do what on Monday?", "decision"),
        ("Should I ask Ocado to rewrite the listing?", "decision"),
        ("What if the shopper uses Vertuo?", "scope"),
        ("Why did Torrié beat us?", "shortlists"),
        ("How do we know it worked?", "decision"),
        ("What do I tell my boss about this?", "decision"),
        ("Is the feed wrong?", "decision"),
        ("Did we lose sales?", "scope"),
        ("Who acts next?", "decision"),
        ("What did the shopper see?", "destination"),
        ("What can I claim?", "shortlists"),
    ],
)
def test_first_visit_questions(text, method):
    guide = lead.Guide(default_plugin())
    question = Question(text=text)
    assert guide.route(question, []) == "case_" + method
    answer = getattr(guide, method)()["answer"]
    assert {
        "shortlists": "cannot establish a visibility rate",
        "scope": "cannot establish sales",
        "destination": "do not know what the shopper saw",
        "decision": "ecommerce lead",
    }[method] in answer


def test_one_platform_excludes_other_answers_and_raw_provider_data():
    guide = lead.PlatformGuide(default_plugin(), "Google AI Mode")
    rows = [
        {"origin": "serpapi", "surface": "Google AI Mode", "text": "secret"},
        {"origin": "validation", "surface": "ChatGPT Search", "text": "secret"},
        {"origin": "exploration", "surface": "ChatGPT Dots", "text": "secret"},
    ]
    report = guide.report(Question(text="What is available?"), rows)
    assert "0 of 12 planned" in report["answer"] and "0 validation" in report["answer"]
    assert "1 provider" in report["answer"] and "secret" not in json.dumps(report)


def test_platform_personal_counts_ignore_other_revisions():
    guide = lead.PlatformGuide(default_plugin(), "Google AI Mode")
    guide.surface = "ChatGPT Dots"
    rows = [
        {"origin": "exploration", "surface": "ChatGPT Dots", "revision": guide.study.revision},
        {"origin": "exploration", "surface": "ChatGPT Dots", "revision": "older"},
        {"origin": "exploration", "surface": "ChatGPT Search", "revision": guide.study.revision},
    ]
    result = guide.report(Question(text="What evidence?"), rows)
    assert "0 exploratory, 1 personal case" in result["answer"]
    assert result["matches"] == []

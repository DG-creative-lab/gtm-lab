"""The case must remain portable, verifiable and separate from campaign counts."""

import json
from urllib.parse import urlparse

import pytest

from evaluations.objectives_trial import fixture
from gtm_lab.bootstrap import default_plugin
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

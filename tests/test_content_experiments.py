"""A human card judgement must never become a consumer-platform observation."""

from collections import Counter
from copy import deepcopy

import pytest
from paired_fixtures import child
from paired_fixtures import content_sample as sample

from gtm_lab.plugins.ai_visibility.evaluators.answers import assess_output
from gtm_lab.plugins.ai_visibility.experiments import content
from gtm_lab.plugins.ai_visibility.merchant_pages import TORRIE


def test_isolated_placement_stable_order_and_review_scoring():
    s, rows = sample()
    copy = deepcopy(rows)
    data = content.report(s, rows)["contentExperiment"]
    assert data == content.report(s, rows[::-1])["contentExperiment"]
    local = data["local"]
    assert len(local["trials"]) == 8 and local["result"] is None
    for before, after in zip(local["trials"][:4], local["trials"][4:], strict=True):
        assert before["promoted"] != after["promoted"]
        for key in ("sku", "price", "title", "url", "factor", "first"):
            assert before[key] == after[key]
        assert Counter((before["summary"] + " " + before["detail"]).split()) == Counter(
            (after["summary"] + " " + after["detail"]).split()
        )
    assert local["rival"]["url"] == TORRIE
    choices = [
        "Grind" if t["promoted"] and t["factor"] == "purchase" else "Neither"
        for t in local["trials"]
    ]
    action = content.Review(approved=True, basis=data["basis"], choices=choices)
    updated, result = content.record(s, rows, action)
    assert [r["after"] for r in result] == [0, 2]
    assert all(r["before"] == 0 for r in result)
    s.merchant = updated
    assert content.report(s, rows)["contentExperiment"]["local"]["result"] == result
    assert rows == copy
    s.merchant["checked"] = "other"
    new = content.report(s, rows)["contentExperiment"]
    assert new["prior"] and new["local"]["result"] is None
    with pytest.raises(ValueError):
        content.record(s, rows, action)


def test_occasion_scored_by_paired_explicit_pick_with_direction_and_uncertainty():
    s, rows = child()
    report = content.report(s, rows)
    assert "Synthetic" in report["answer"]
    platforms = {p["surface"]: p for p in report["contentExperiment"]["platforms"]}
    muse = platforms["Meta Muse"]
    assert muse["Torrié"]["gains"] == muse["Grind"]["losses"] == 4
    assert muse["Torrié"]["delta"] == 100 and muse["Grind"]["delta"] == -100
    assert muse["Torrié"]["change_interval"][0] <= 0
    assert platforms["ChatGPT Search"]["Grind"]["ties"] == 4
    assert "direction unresolved" in report["answer"]
    assert "contentExperiment" not in content.report(s, rows[:-1])
    rows[-1]["review"]["label"] = "incompatible"
    assert "incompatible" in content.report(s, rows)["answer"]


@pytest.mark.parametrize(
    "prompt",
    ["No occasion.", "Aim for after dinner and for after dinner.", "For after dinner only."],
)
def test_unsafe_prompt_rewrite_held(prompt):
    with pytest.raises(ValueError):
        content.neutral(prompt)


def test_missing_merchant_evidence_does_not_block_independent_prompt_test():
    s, rows = sample()
    s.merchant["pages"]["torrie"] = {"error": "Unavailable"}
    data = content.report(s, rows)["contentExperiment"]
    assert data["local"] is None and data["occasion"]["planned"] == 48
    assert "contentExperiment" not in content.report(s, rows[:-1])
    event = {"tool": "test_product_content", "result": {"contentExperiment": data}}
    assert assess_output([event], "ChatGPT preferred the new page.")["state"] == "review"

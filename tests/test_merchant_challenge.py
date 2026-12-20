"""Offline controls for the merchant comparison. No credentials or external traffic."""

import asyncio
import json
from io import StringIO

import pytest

from evaluations.knowledge_score import read
from evaluations.merchant_challenge import ASK, FORMAT, cases
from evaluations.merchant_score import DIAGNOSTIC, RUN, grade
from evaluations.skill_comparison import WithoutSkills, exercise
from gtm_lab.plugins.ai_visibility.plugin import Visibility


def test_merchant_evidence_survives_skill_switch(tmp_path):
    out = StringIO()
    asyncio.run(
        exercise(
            out,
            None,
            cases(tmp_path),
            {"lean": Visibility, "off": WithoutSkills},
            {k: ("lean", "off") for k in ASK},
            {k: q + FORMAT for k, q in ASK.items()},
        )
    )
    rows = [json.loads(line) for line in out.getvalue().splitlines()]
    assert len(rows) == 6
    for lean, control in zip(rows[::2], rows[1::2], strict=True):
        assert lean["inputs"] == control["inputs"]
        assert lean["tools"] == control["tools"] == ["discover_sources", "verify_coverage"]
        assert lean["observations"] == control["observations"]
        assert lean["skills"] == ["digital_coverage"] and not control["skills"]
        assert lean["references"] == lean["tools"] and not control["references"]


@pytest.mark.parametrize("path", [RUN, DIAGNOSTIC])
def test_merchant_trace_controls(path):
    rows = read(path)
    scores = grade(rows)
    matches = {arm: sum(values[k] for k in ASK) for arm, values in scores.items()}
    expected = (
        {"prior": 1, "lean": 1, "off": 2} if path == RUN else {"prior": 3, "lean": 3, "off": 3}
    )
    assert matches == expected
    for change in (
        {"inputs": "different"},
        {"skills": ["digital_coverage"]},
        {"observations": []},
        {"observations": ["changed"] * len(rows[2]["tools"])},
        {"requests": 6},
    ):
        invalid = rows.copy()
        invalid[2] = invalid[2] | change
        with pytest.raises(ValueError):
            grade(invalid)
    invalid = [r | {"answer": "UNSUPPORTED"} for r in rows]
    assert not any(result[k] for result in grade(invalid).values() for k in ASK)


@pytest.mark.parametrize("status", ["Sold out", "Order option"])
def test_only_explicit_variant_review_supports_generic_seller_status(status):
    from gtm_lab.plugins.ai_visibility.discovery import (
        Action,
        Board,
        Page,
        update,
        verification_report,
    )

    brief = {"brand": "Example", "item": "Small bag", "market": "IE"}
    pilot = {"brand": "Grind", "item": "Decaf pods", "market": "UK"}
    page = Page(url="https://shop.example/item", label="Shop", origin="Imported link")
    board = Board(pages=[page])

    def review(match, campaign=brief):
        action = Action(
            revision=board.stamp,
            action="review",
            urls=[page.url],
            evidence={
                "kind": "Retailer",
                "availability": status,
                "match": match,
                "pack": 2,
                "note": "Exact variant B1, €27 delivered. Verify at checkout.",
            },
        )
        return update(board, action, campaign)

    family = verification_report(review("Product family"), brief)
    headline = "Sold out at review" if status == "Sold out" else "Order options recorded"
    assert headline not in family["answer"]
    assert "Confirm the exact variant" in family["sources"][0]["claim"]
    exact = review("Exact variant")
    assert exact.pages[0].finding.reviewer == "Operator"
    report = verification_report(exact, brief)
    assert headline in report["answer"]
    claim = report["sources"][0]["claim"]
    assert "Exact variant · 2 units" in claim and "€27 delivered" in claim
    assert "blend" not in claim and "remain unverified" not in report["answer"]
    with pytest.raises(ValueError, match="pilot"):
        review("Exact variant", pilot)
    with pytest.raises(ValueError, match="campaign variant"):
        review("Named blend")

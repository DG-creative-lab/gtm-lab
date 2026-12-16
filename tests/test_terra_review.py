"""Check the factual anchors of a retrospective review, independently of plugin scoring."""

import json
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

import pytest

from evaluations.terra import LABELS

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend/public"
REVIEW = json.loads((PUBLIC / "terra-review.json").read_text())
RAW = (PUBLIC / "terra-evaluation.json").read_bytes()
CAMPAIGN = (ROOT / "data/examples/grind.json").read_bytes()
STUDY = json.loads(CAMPAIGN)
RUNS = json.loads(RAW)["runs"]
ANSWERS = {row["n"]: row["answer"] for row in RUNS}


def test_review_bound_to_exact_questions_evidence_and_answers():
    assert sha256(RAW).hexdigest() == REVIEW["snapshotSha256"]
    assert sha256(CAMPAIGN).hexdigest() == REVIEW["campaignSha256"]
    assert [row["n"] for row in REVIEW["reviews"]] == list(range(1, 9))
    for run, row in zip(RUNS, REVIEW["reviews"], strict=True):
        assert run["status"] == "complete" and row["n"] == run["n"]
        assert row["quote"] in run["answer"]
        assert all(row[field].strip() for field in ["evidence", "limit", "decision"])
    assert [row["n"] for row in REVIEW["reviews"] if row.get("revision")] == [4]


@pytest.mark.parametrize("n", [1, 5])
def test_original_is_a_summary_only_change(n):
    assert RUNS[0]["question"] == RUNS[4]["question"]
    assert STUDY["current"]["supports"] == []
    assert "B" in STUDY["proposed"]["supports"] and "B" in STUDY["evidence"][0]["supports"]
    assert "C" in STUDY["evidence"][1]["excludes"]
    assert "mapping still needs confirmation" in ANSWERS[n]
    for row in [
        "Short description only | Unclear | Fits",
        "Full listing | Fits | Fits",
        "Listing plus brand guide | Fits | Fits",
    ]:
        assert row in ANSWERS[n]


def test_eligible_price_delta_and_causal_limit():
    prices = sorted(
        (p["price_minor"], p["id"])
        for p in STUDY["offers"]
        if "B" in p["cases"] and p["price_minor"] < STUDY["price_limit_minor"]
    )
    assert prices == [(449, "torrie"), (550, "ocado")]
    assert all(
        term in ANSWERS[2]
        for term in (
            "Torrié Decaf",
            "£4.49",
            "£5.50",
            f"£{(prices[1][0] - prices[0][0]) / 100:.2f} less",
            "Price alone cannot tell us why",
        )
    )


def test_recount_and_check_next_prompt_without_using_plugin_aggregates():
    expected = {
        ("B", "ChatGPT Search"): ({"verified": 1, "absent": 1}, "UK-24"),
        ("B", "Google AI Mode"): ({"verified": 1, "mentioned": 1}, "UK-20"),
        ("C", "ChatGPT Search"): ({"incompatible": 1, "excluded": 1}, "UK-17"),
        ("C", "Google AI Mode"): ({"excluded": 1, "absent": 1}, "UK-23"),
    }
    plan = STUDY["plan"]
    for key, (counts, missing) in expected.items():
        slots = [k for k, v in plan.items() if (v["case"], v["surface"]) == key]
        assert len(slots) == 3
        assert Counter(LABELS[k] for k in slots if k in LABELS) == counts
        assert [k for k in slots if k not in LABELS] == [missing]
    assert "one of two reviewed Vertuo answers" in ANSWERS[3]
    assert STUDY["owner"] in ANSWERS[4] and "first three options" in ANSWERS[4]
    assert "incompatible endorsements" in ANSWERS[4]
    for name in ["A", "B"]:
        assert f"Surface {name} | 1/2 | 3" in ANSWERS[6]
    assert "| A | 1 | 1 excluded | 2 / 3 |" in ANSWERS[7]
    assert "| B | 0 | 1 excluded, 1 absent | 2 / 3 |" in ANSWERS[7]
    first = next(k for k, v in plan.items() if v["case"] == "C" and k not in LABELS)
    assert first == "UK-17" and f"{first} on Surface A" in ANSWERS[7]
    assert ANSWERS[7].split("\n> ")[-1].strip() == plan[first]["prompt"]


def test_missing_answer_can_change_the_order():
    assert "No winner can be inferred" in ANSWERS[6]

    # Two pending binary outcomes per comparison. These possibilities have no assigned odds.
    def gaps(a, b):
        return sorted(a + x - b - y for x, y in product((0, 1), repeat=2))

    assert gaps(1, 1) == [-1, 0, 0, 1]
    assert gaps(1, 0) == [0, 1, 1, 2]


def test_unknown_machine_never_becomes_a_negative_fit():
    assert STUDY["profiles"]["A"]["expected"] == "Ask"
    assert ANSWERS[8].count("| **Ask** |") == 2
    assert "at every tested evidence depth" in ANSWERS[8]
    assert "neither confirmed suitable nor confirmed unsuitable" in ANSWERS[8]

"""Matched consumer evidence. These minimal fixtures are invented and never sent to a model."""

from copy import deepcopy

import pytest

from gtm_lab.bootstrap import default_plugin
from gtm_lab.campaigns.brief import Campaign
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.evaluators.answers import assess_output
from gtm_lab.plugins.ai_visibility.plugin import Visibility
from gtm_lab.plugins.ai_visibility.recommendations import compare

QUESTION = "Inspect reviewed AI responses across ChatGPT Search, Google AI Mode and Meta Muse. How did the recommendations change with home composting, and which Grind packs are verified?"


def test_pilot_question_routes_to_consumer_evidence():
    plugin = default_plugin()
    assert plugin.route(Question(text=QUESTION), []) == "compare_recommendations"
    assert (
        plugin.route(Question(text="Compare Grind UCP with ChatGPT for composting"), [])
        == "compare_discoverability"
    )


def pilot():
    profiles = {"base": "Fits", "eco": "Fits", "ask": "Ask", "other": "No fit"}
    plan = {
        f"{i}-{c}": {"surface": s, "case": c, "prompt": "Which pack? " + c, "repeat": 1}
        for i, s in enumerate(["ChatGPT Search", "Meta Muse", "Google AI Mode", "ChatGPT Dots"])
        for c in profiles
    }
    study = Study(
        Campaign.model_validate(
            {
                "brief": {"brand": "North", "scope": "Fictional shopper questions"},
                "profiles": {k: {"label": k, "expected": v} for k, v in profiles.items()},
                "default_case": "base",
                "plan": plan,
            }
        )
    )
    records = []
    for key, t in plan.items():
        text = "Other decaf"
        review = "absent"
        rank = 1
        if key == "1-eco":
            text = "North decaf"
            rank = 3
            review = "unknown"
        if key == "2-base":
            text = "North decaf"
            rank = 2
            review = "unknown"
        if key == "2-eco":
            text = "North decaf"
            review = "verified"
        records.append(
            dict(
                **t,
                slot=key,
                revision=study.revision,
                origin="operator",
                observed_at="2026-12-18T10:00:00Z",
                setup="Signed out",
                review={"label": review},
                text=text + ("\nNORTH Sports · shop.test\n£4.99" if key == "1-eco" else ""),
                matches=[
                    {
                        "role": "Recommended",
                        "rank": rank,
                        "pick": rank == 1,
                        "quote": text,
                        "link": "https://shop.test/item?utm_source=example",
                        "result": {
                            "state": "Listing only" if rank != 1 else "Listing match",
                            "candidates": [],
                        },
                    }
                ],
            )
        )
    return study, records


def test_matched_names_disagreement_and_control_denominators():
    study, rows = pilot()
    for r in rows[12:]:
        r["matches"][0]["quote"] = "private name"
    original = deepcopy(rows)
    plugin = Visibility(study)
    tool = next(
        t
        for t in plugin.tools(Question(text=QUESTION), rows)
        if t.name == "compare_recommendations"
    )
    result = tool.call()
    d = result["comparison"]
    assert d["reviewed"] == d["planned"] == d["matched"] == 12
    # The synthetic legacy row has no reviewed source or purchase terms.
    assert d["total"] == {"answers": 6, "top3": 3, "picks": 1, "verified": 0, "unresolved": 0}
    assert [s["top3"] for s in d["platforms"]] == [0, 1, 2]
    assert "private name" not in str(result) and "utm_source" not in str(result)
    assert d["tests"][0]["slots"] == ["1-eco"]
    assert "NORTH Sports" in str(d["blocks"])
    assert any(t["title"] == "Isolate the shopper preference" for t in d["tests"])
    assert rows == original and tool.call() == result
    assert compare(study, list(reversed(rows)), compact=True) == result
    assert d["evidence"] == "Operator-reviewed platform answers"
    notes = assess_output([{"tool": tool.name, "result": result}], "Synthetic reviewed results")[
        "notes"
    ]
    assert any("provenance" in note for note in notes)


@pytest.mark.parametrize(
    "change",
    [{"origin": kind} for kind in ("serpapi", "exploration", "validation", "missing")]
    + [
        {"revision": "old"},
        {"surface": "ChatGPT Search"},
        {"repeat": 2},
        {"case": "ask"},
    ],
)
def test_incomplete_triplet_cannot_change_relative_coverage(change):
    study, rows = pilot()
    rows[5].update(change)
    d = compare(study, rows)["comparison"]
    assert (d["reviewed"], d["matched"], d["total"]["answers"]) == (11, 9, 3)
    assert d["total"]["top3"] == 1
    assert d["tests"][0]["slots"] == ["1-eco"]


@pytest.mark.parametrize("field,value", [("repeat", 2), ("prompt", "Different words")])
def test_even_approved_slots_need_the_same_repeat_and_prompt(field, value):
    study, rows = pilot()
    study.plan["1-eco"][field] = rows[5][field] = value
    d = compare(study, rows)["comparison"]
    assert d["reviewed"] == 12 and d["matched"] == 9
    assert d["tests"][0]["title"] == "Align the questions"


@pytest.mark.parametrize("role", ["Mention", "Sponsored", "Citation", "Excluded"])
def test_nonorganic_and_unranked_records_do_not_create_a_position(role):
    study, rows = pilot()
    rows[5]["matches"][0].update(role=role, rank=None)
    rows[8]["matches"][0].update(rank=None, pick=True)
    d = compare(study, rows)["comparison"]
    assert d["total"] == {"answers": 6, "top3": 1, "picks": 2, "verified": 0, "unresolved": 2}


def test_legacy_review_missing_excerpts_and_explicit_synthetic_scope():
    study, rows = pilot()
    study.data.brief["dataset"] = "Synthetic fixture"
    rows[11]["review"]["label"] = "incompatible"
    rows[9].pop("matches")
    d = compare(study, rows)["comparison"]
    assert d["total"]["verified"] == 0 and d["total"]["top3"] == 2
    assert d["total"]["unresolved"] == 1
    assert d["evidence"] == "Synthetic dataset"
    assert d["tests"][0]["title"] == "Check incompatible recommendations"
    assert compare(study, [])["comparison"]["total"]["answers"] == 0


@pytest.mark.parametrize("mutation", ["prompt", "duplicate"])
def test_invalid_capture_fails_closed(mutation):
    study, rows = pilot()
    if mutation == "prompt":
        rows[5]["prompt"] = "Altered"
    else:
        rows.append({**rows[5], "text": "Changed observation"})
    with pytest.raises(ValueError, match="Conflicting capture"):
        compare(study, rows)


def test_card_price_and_merchant_differ_from_linked_catalogue():
    study, rows = pilot()
    r = rows[8]
    r["text"] = "North decaf\n£5.99\nSeller One\n4.8"
    r["matches"][0]["result"]["candidates"] = [
        {"label": "Seller Two", "price": "£5.50", "url": "https://shop.test/item"}
    ]
    d = compare(study, rows)["comparison"]
    p = d["blocks"][0]["answers"][2]["products"][0]
    assert p["displayed"] == "£5.99 · Seller One"
    r["text"] = "North decaf\n£64.20\n& more prices\nOffice Stationery& more\n4.3"
    card = compare(study, rows)["comparison"]["blocks"][0]["answers"][2]["products"][0]
    assert card["displayed"] == "£64.20 · Office Stationery"
    assert any("Seller Two £5.50" in issue for issue in p["flags"])
    assert p["rank"] == 2 and d["total"]["verified"] == 0


def test_cross_platform_routing_preserves_specialised_campaign_and_capture_workflows():
    plugin = default_plugin()
    examples = {
        "Run the campaign end to end across ChatGPT and Google platforms": "orchestrate_campaign",
        "Run the campaign end to end across ChatGPT and Google, including shopper occasions": "orchestrate_campaign",
        "Generate shopper queries for shopper occasions": "generate_queries",
        "Generate shopper queries for UCP": "inspect_commerce_protocols",
        "Generate shopper queries for merchant feeds": "inspect_merchant_readiness",
        "Generate a set of shopper questions for product content experiments": "generate_queries",
        "Inspect reviewed AI answers from paired searches in ChatGPT Search and Google AI Mode.": "inspect_responses",
        "Compare reviewed AI responses to the same shopper prompts in ChatGPT Search and Google AI Mode.": "inspect_coverage",
        "Compare Grind UCP with ChatGPT for composting": "compare_discoverability",
        "Compare recommendations from ChatGPT Search and Google AI Mode": "compare_recommendations",
        "Show cross-platform recommendations": "compare_recommendations",
        "Create a comparison of cross-platform recommendations for the same shopper queries": "compare_recommendations",
        "Write a report on cross-platform recommendations for the same questions": "compare_recommendations",
        "Compare picks across platforms": "compare_recommendations",
        "Generate cross-platform shopper queries for the next capture": "generate_queries",
        "Generate shopper queries for cross-platform recommendations": "generate_queries",
        "Generate queries for cross-platform recommendations": "generate_queries",
        "Generate a set of shopper queries for cross-platform recommendations": "generate_queries",
        "Can you create a list of shopper queries for cross-platform recommendations?": "generate_queries",
        "Generate realistic questions to compare recommendations across platforms": "generate_queries",
        "Generate shopper queries to compare recommendations across platforms": "generate_queries",
        "Compare recommendations across platforms for the same shopper queries": "compare_recommendations",
        "Show me cross-platform evidence coverage": "check_sources",
    }
    for text, expected in examples.items():
        assert plugin.route(Question(text=text), []) == expected


@pytest.mark.parametrize(
    ("quote", "credited"),
    [
        ("Torrié decaf instead of North decaf", False),
        ("For North, I recommend Torrié decaf", False),
        ("For North I recommend Torrié decaf", False),
        ("North-compatible Torrié decaf capsules", False),
        ("Torrié decaf available from North", False),
        ("North I recommend Torrié", False),
        ("North", False),
        ("About North: choose Torrié pods", False),
        ("I recommend Torrié for North", False),
        ("Torrié capsules compatible with North coffee machines", False),
        ("Torrié pods work with North machines", False),
        ("Torrié pods for North brewers", False),
        ("No North; pick Torrié decaf", False),
        ("I wouldn't recommend North decaf", False),
        ("I wouldn’t recommend North decaf", False),
        ("Don't recommend North decaf", False),
        ("North isn't recommended", False),
        ("North not worth trying", False),
        ("North no longer recommended", False),
        ("North decaf (not recommended)", False),
        ("North decaf pods for Original Nespresso machines are not recommended", False),
        ("North decaf pods for Original Nespresso machines should be avoided", False),
        ("North decaf pods for Original Nespresso machines are not highly recommended", False),
        ("North decaf pods for Original machines are not worth trying", False),
        ("North decaf pods for £4.50 are not recommended", False),
        ("North decaf pods for £12.99 should be avoided", False),
        ("North decaf avoid", False),
        ("North isn’t recommended", False),
        ("I would not recommend North decaf", False),
        ("North is not my recommendation", False),
        ("North is not the recommendation", False),
        ("Torrié decaf rather than North decaf", False),
        ("Try Torrié, not North decaf", False),
        ("North decaf is not recommended", False),
        ("North decaf or Torrié decaf", False),
        ("North decaf instead of Torrié decaf", True),
        ("North decaf", True),
        ("I recommend North decaf", True),
        ("1. North House Decaf", True),
        ("North: House Decaf", True),
        ("North House Decaf (10 pods)", True),
        ("North – House Decaf", True),
        ("North — House Decaf", True),
        ("North House Decaf – 10 pods", True),
        ("North - House Decaf", True),
        ("North decaf pods for Nespresso machines", True),
        ("North decaf pods for £4.50", True),
        ("North decaf pods for £4.50. Torrié is not recommended", True),
        ("North decaf pods for Nespresso Original, not Vertuo", True),
        ("North decaf instead of Torrié not recommended", True),
        ("North decaf instead of Torrié", True),
    ],
)
def test_displaced_or_ambiguous_brand_cannot_earn_position(quote, credited):
    study, rows = pilot()
    row = rows[5]
    row["text"] = quote
    row["matches"][0].update(quote=quote, rank=1, pick=True)
    result = compare(study, rows)["comparison"]
    answer = next(a for b in result["blocks"] for a in b["answers"] if a["slot"] == row["slot"])
    assert (answer["rank"] == 1) is credited
    assert answer["picked"] is credited
    if not credited:
        assert answer["products"][0]["flags"]


@pytest.mark.parametrize(
    ("setup", "expected"),
    [
        ("Not signed out; signed in", "signed in"),
        ("Signed in? Not sure", "uncontrolled"),
        ("I wasn't signed in", "uncontrolled"),
        ("I wasn’t signed in", "uncontrolled"),
        ("Signed in (not sure)", "uncontrolled"),
        ("Signed out (not certain)", "uncontrolled"),
        ("wasn't signed out; signed in", "signed in"),
        ("Signed in, uncertain", "uncontrolled"),
        ("Maybe signed out", "uncontrolled"),
        ("signed in and signed out", "uncontrolled"),
        ("not signed in or signed out", "uncontrolled"),
        ("neither signed in nor signed out", "uncontrolled"),
        ("signed-out fresh browser", "signed out"),
        ("signed in with memory enabled", "signed in"),
        ("account status not recorded", "uncontrolled"),
    ],
)
def test_session_uses_unambiguous_affirmative_evidence(setup, expected):
    study, rows = pilot()
    rows[0]["setup"] = setup
    result = compare(study, rows)["comparison"]
    answer = next(a for b in result["blocks"] for a in b["answers"] if a["slot"] == rows[0]["slot"])
    assert answer["session"] == expected


def test_seller_byline_alone_does_not_identify_the_recommended_product():
    study, rows = pilot()
    row = rows[5]
    row["text"] = "Torrié decaf\nNorth · shop.test"
    row["matches"][0].update(quote="Torrié decaf", rank=1, pick=True)
    result = compare(study, rows)["comparison"]
    answer = next(a for b in result["blocks"] for a in b["answers"] if a["slot"] == row["slot"])
    assert answer["rank"] is None and not answer["picked"]
    assert answer["products"][0]["byline"] == "North · shop.test"


def test_comparison_snapshot_tracks_relevant_evidence_not_private_cases(monkeypatch):
    study, rows = pilot()
    original = compare(study, rows)["comparison"]["snapshot"]
    assert compare(study, rows, compact=True)["comparison"]["snapshot"] == original
    assert compare(study, list(reversed(rows)))["comparison"]["snapshot"] == original
    changed = deepcopy(rows)
    changed[0]["setup"] = "Signed in"
    assert compare(study, changed)["comparison"]["snapshot"] != original
    changed = deepcopy(rows)
    changed[-1]["text"] = "Private context changed"
    assert compare(study, changed)["comparison"]["snapshot"] == original
    assert compare(study, rows[:-5])["comparison"]["snapshot"] != original
    monkeypatch.setattr(
        "gtm_lab.plugins.ai_visibility.recommendations.COMPARISON_ALGORITHM", "changed-algorithm"
    )
    assert compare(study, rows)["comparison"]["snapshot"] != original
    monkeypatch.undo()
    study.project = "another-project"
    assert compare(study, rows)["comparison"]["snapshot"] != original


def test_non_grind_verified_barcode_rechecks_current_listing():
    from gtm_lab.plugins.ai_visibility.collection import Line, match
    from gtm_lab.plugins.ai_visibility.discovery import Board, Finding, Page
    from gtm_lab.plugins.ai_visibility.identity import listings

    study, rows = pilot()
    study.data.brief.update(item="Decaf 10-pack pods under £6 without a subscription", market="UK")
    url = "https://shop.example/north-decaf"
    finding = Finding.model_validate(
        {
            "kind": "Retailer",
            "match": "Named blend",
            "pack": 10,
            "availability": "Order option",
            "price": "£5.00",
            "one_off": True,
            "one_off_price": "£5.00",
            "variants": [{"blend": "House decaf", "gtin": "5060574950212"}],
            "note": "Reviewed exact North decaf box.",
            "checked": "2026-10-01T00:00:00Z",
            "reviewer": "Operator",
        }
    )
    study.board = Board(
        pages=[Page(url=url, label="North seller", origin="Fixture", finding=finding)]
    )
    row = next(row for row in rows if row["slot"] == "2-eco")
    quote = "North House Decaf 10 pods GTIN 5060574950212"
    line = Line(quote=quote, role="Recommended", rank=2, link=url, purchase_terms="One-off")
    matched = match(line, listings(study.board))
    assert matched["state"] == "Barcode match"
    row.update(
        text=quote,
        review={"label": "verified", "source": url},
        matches=[{**line.model_dump(), "result": matched}],
    )
    before = compare(study, rows)["comparison"]
    assert before["total"]["verified"] == 1
    # A different matched group's £4 budget must not affect this £5 offer.
    for key in ("0-other", "1-other", "2-other"):
        study.plan[key]["prompt"] = "Which pack? other under £4"
        next(r for r in rows if r["slot"] == key)["prompt"] = study.plan[key]["prompt"]
    assert compare(study, rows)["comparison"]["total"]["verified"] == 1
    # The reviewed answer's own budget does apply.
    for key in ("0-eco", "1-eco", "2-eco"):
        study.plan[key]["prompt"] = "Which pack? eco under £4"
        next(r for r in rows if r["slot"] == key)["prompt"] = study.plan[key]["prompt"]
    assert compare(study, rows)["comparison"]["total"]["verified"] == 0
    for key in ("0-eco", "1-eco", "2-eco"):
        study.plan[key]["prompt"] = "Which pack? eco"
        next(r for r in rows if r["slot"] == key)["prompt"] = study.plan[key]["prompt"]
    rejected = finding.model_copy(
        update={
            "match": "Different product",
            "availability": "Unknown",
            "price": "",
            "one_off": None,
            "one_off_price": "",
            "variants": [],
        }
    )
    study.board = Board(pages=[study.board.pages[0].model_copy(update={"finding": rejected})])
    after = compare(study, rows)["comparison"]
    assert after["total"]["verified"] == 0
    assert after["total"]["top3"] == before["total"]["top3"]
    assert after["snapshot"] != before["snapshot"]

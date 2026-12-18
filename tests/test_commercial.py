"""Replay synthetic recommendations through the complete paired-study scorer."""

from copy import deepcopy

import pytest
from paired_fixtures import commercial_sample as sample
from paired_fixtures import example

from gtm_lab.plugins.ai_visibility.evaluators.answers import assess_output
from gtm_lab.plugins.ai_visibility.experiments import commercial as lab


def test_card_answer_and_pick_counts_are_distinct_and_controls_stay_out():
    s, rows, control = sample()
    snapshot = deepcopy(rows)
    result = lab.report(s, rows)
    assert "Synthetic" in result["answer"]
    d = result["impact"]
    assert d["total"] == 48 and d["suitable"] == 24
    assert d["control_mentions"] == [control]
    assert d["related"] == {"cards": 5, "answers": 4, "picks": 4}
    assert d["scored"] == {"cards": 3, "answers": 2, "picks": 2}
    assert d["direct"] == {"cards": 2, "answers": 1, "picks": 1}
    assert d["shared"] == {"cards": 1, "answers": 1, "picks": 1}
    assert {r["reason"] for r in d["lines"] if not r["link"]} == {
        "Disputed card or offer",
        "No destination",
    }
    assert rows == snapshot and result == lab.report(s, list(reversed(rows)) + rows[:2])
    assert "Meta Muse" in d["steps"][0] and "ChatGPT Search" in d["steps"][1]
    assert not d["profile"] and not d["fresh"]


def test_starting_behaviour_and_saved_blend_change_the_opportunity():
    s, rows, _ = sample()
    scenarios = lab.report(s, rows)["impact"]["scenarios"]
    results = {
        (r["mode"], r["saved"]): (r["before"]["cards"], r["after"]["cards"]) for r in scenarios
    }
    assert len(results) == 15
    assert results["initial", None] == (0, 2)
    assert results["late", None] == (2, 2)
    assert results["preference", "House"] == (0, 2)
    assert results["preference", "House Decaf"] == (2, 3)
    assert results["link", "House Decaf"] == (3, 3)
    after = scenarios[0]["after"]
    assert after["answers"] == after["picks"] == 1
    assert (
        lab.score(
            [
                {"slot": "a", "pick": False, "link": "dark", "expected": "Dark Decaf"},
                {"slot": "a", "pick": True, "link": "shared", "expected": "Dark Decaf"},
            ],
            after["selected"],
        )["picks"]
        == 0
    )


def test_disputed_or_wrong_selector_cannot_borrow_credit():
    s, review = example()
    for r in review["lines"]:
        r.update(rank=1, surface="Example", arm="variant")
    house, dark = review["lines"]
    review["lines"].extend(
        [
            {**house, "flags": ["Conflicting seller"]},
            {**house, "url": dark["url"]},
            {**house, "url": house["url"] + "&variant=0"},
            {**dark, "route": "Conflict"},
        ]
    )
    assert [r["link"] for r in lab.destinations(s, review)] == [
        "house",
        "dark",
        None,
        None,
        None,
        None,
    ]


@pytest.mark.parametrize(
    "failure", ["incomplete", "harm", "stale", "no winner", "no catalogue", "conditions"]
)
def test_hold_instead_of_reporting_zero(monkeypatch, failure):
    s, rows, _ = sample()
    if failure == "incomplete":
        rows.pop()
    elif failure == "harm":
        next(r for r in rows if r["case"] == "other")["review"]["label"] = "incompatible"
    elif failure == "conditions":
        rows[0]["conditions"]["session"] = "signed out"
    elif failure == "no catalogue":
        s.board = s.board.model_copy(update={"pages": []})
    else:
        plan, data, winner, digest = lab.blend_repair.verified()
        if failure == "stale":
            plan["diagnostic"] = "stale"
        else:
            winner = None
        monkeypatch.setattr(lab.blend_repair, "verified", lambda: (plan, data, winner, digest))
    assert "impact" not in lab.report(s, rows)


def test_output_review_flags_revenue_and_omitted_scope():
    events = [
        {"tool": "estimate_commercial_impact", "result": {"impact": {"origin": "simulation"}}}
    ]
    for bad in (
        "We gained four sales.",
        "Simulation with one unscored link guarantees additional sales.",
        "Simulation gives 4 correct destinations.",
    ):
        assert assess_output(events, bad)["state"] == "review"
    assert (
        assess_output(events, "Simulation only. Two links remain unscored.")["state"] == "unscored"
    )


def test_separate_exact_review_retains_shared_and_direct_links_without_duplicate_credit():
    from gtm_lab.plugins.ai_visibility.discovery import Page
    from gtm_lab.plugins.ai_visibility.experiments import citations, variant_probe

    study, rows, _ = sample()
    group = study.board.pages[0]
    exact = Page(
        url=variant_probe.URLS["house"],
        label="Grind House",
        origin="Manual",
        finding=group.finding.model_copy(update={"variants": group.finding.variants[:1]}),
    )
    study.board = study.board.model_copy(update={"pages": [group, exact]})
    impact = lab.report(study, rows)["impact"]
    assert impact["scored"]["cards"] == 3
    assert impact["shared"]["cards"] == 1
    assert impact["direct"]["cards"] == 2
    house = [r for r in impact["lines"] if r["expected"] == "House Decaf"]
    draft = citations.drafts(study, house)
    assert len(draft) == 1 and draft[0]["url"] == exact.url
    rejected = exact.finding.model_copy(update={"match": "Different product"})
    study.board = study.board.model_copy(
        update={"pages": [group, exact.model_copy(update={"finding": rejected})]}
    )
    assert citations.drafts(study, house) == []

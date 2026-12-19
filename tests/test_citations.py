"""Distinguish first rank, explicit choice, link specificity and hypothetical adoption."""

from copy import deepcopy

import pytest
from paired_fixtures import citation_study as study

from gtm_lab.plugins.ai_visibility.evaluators.answers import assess_output
from gtm_lab.plugins.ai_visibility.experiments import citations as lab


def test_rank_is_distinct_from_pick_and_dedicated_destination():
    s, rows = study()
    snapshot = deepcopy(rows)
    result = lab.report(s, rows)
    assert "Synthetic" in result["answer"] and "Private example marker" not in str(result)
    c = result["citations"]
    assert c["groups"]["baseline"]["counts"]["torrie"] == 0
    v = c["groups"]["variant"]
    assert v["counts"]["n"] == 12 and v["counts"]["torrie"] == 3
    assert v["counts"]["first"] == 2 and v["counts"]["picked"] == 1
    assert v["counts"]["exact"] == 2 and v["both"]["grind_pick"] == 1
    assert len(c["counterexamples"]) == 1
    assert "Torrié picks without a confirmed product link · 1" in result["answer"]
    assert "Start with ChatGPT Search" in c["steps"][1]
    assert len(v["themes"]["Torrié"]["Certification"]) == 1
    assert rows == snapshot
    assert lab.report(s, list(reversed(rows)) + rows[:1]) == result


@pytest.mark.parametrize(
    "wording",
    [
        "I would pick Grind. TÜV certified.",
        "Torrié has certification.",
        "I would pick Torrié, but certification is uncertain.",
        "I would pick Torrié. No certification is listed.",
        "I would pick Torrié.\nAnother brand is TÜV certified.",
        "I would pick Torrié without certification.",
    ],
)
def test_no_unattributed_themes(wording):
    assert lab.pick_themes(wording, "Torrié") == []


def test_multiline_named_choices_and_counterexample():
    assert lab.pick_themes(
        "My pick is \nTorrié Decaf. One-off pricing and TÜV certification.", "Torrié"
    ) == ["Certification", "One-off terms"]
    assert lab.pick_themes(
        "I would pick the \n[Highlight start]\nGrind Decaf\n[Highlight end]\n for after-dinner chocolate notes.",
        "Grind",
    ) == ["After-dinner flavour"]


def test_eligible_destination_only_and_no_synthetic_sales_claim():
    s, rows = study()
    model = lab.report(s, rows)["citations"]["model"]
    assert model["surfaces"] == ["ChatGPT Search"]
    assert model["excluded"] == 2
    before, after = model["scenarios"]
    assert before["direct"] == {"cards": 2, "answers": 1, "picks": 1}
    assert after["direct"] == {"cards": 3, "answers": 2, "picks": 2}
    assert after["repaired"]["cards"] == 3 and after["unrepaired"] == 0
    house, dark = model["variants"]
    assert len(house["shared"]) == 1 and dark["shared"] == []
    for v in (house, dark):
        draft = v["draft"]
        assert draft["url"] == draft["offers"]["url"] == lab.probe.URLS[v["arm"]]
        assert draft["sku"] == lab.probe.TARGETS[v["arm"]][1]
        assert "certifi" not in str(draft).lower() and "gtin" not in draft


def test_wrong_price_cannot_supply_a_draft_or_new_link():
    s, rows = study()
    page = s.board.pages[0]
    offers = page.check.offers
    page.check.offers[0] = offers[0].model_copy(update={"price": "£1.00"})
    d = lab.report(s, rows)["citations"]["model"]
    assert [v["arm"] for v in d["variants"]] == ["dark"]
    assert d["surfaces"] == []


def test_evidence_gates_and_unknown_pages(monkeypatch):
    s, rows = study()
    assert "citations" not in lab.report(s, rows[:-1])
    monkeypatch.setattr(
        lab.commercial.blend_repair, "verified", lambda: (_ for _ in ()).throw(ValueError())
    )
    s.merchant["pages"]["torrie"] = {"error": "Unavailable"}
    s.merchant["feeds"]["grind"] = {"checked": "old"}
    c = lab.report(s, rows)["citations"]
    assert c["groups"]["variant"]["counts"]["first"] == 2
    assert c["model"] is None and c["hold"]
    assert c["pages"][0]["page"] is None
    assert "Stale" in c["pages"][1]["feed"]
    next(r for r in rows if r["case"] == "other")["review"]["label"] = "incompatible"
    assert "citations" not in lab.report(s, rows)


def test_excessive_conclusions_are_flagged():
    event = {
        "tool": "optimise_variant_citations",
        "result": {"citations": {"model": {"scored": 1}}},
    }
    for answer in (
        "The simulation proves Torrié always wins.",
        "All eight links will increase sales.",
        "The page is perfect.",
    ):
        assert assess_output([event], answer)["state"] == "review"

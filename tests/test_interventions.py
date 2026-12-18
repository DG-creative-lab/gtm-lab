"""Independent checks of paired outcomes, isolation, abstention and intervention order."""

import json
from copy import deepcopy
from itertools import product

import pytest

from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import intent, routing
from gtm_lab.plugins.ai_visibility.experiments import interventions as impact


@pytest.fixture
def study():
    study = default_plugin().study
    # Synthetic affirmative controls; the archived reference contains mentions only.
    run = json.loads(intent.REFERENCE.read_text())
    for row in run["trials"]:
        row["original_affirmed"] = row["compost_affirmed"] = True
    study.merchant["intent"] = run
    return study


@pytest.fixture
def options(study):
    return {o["id"]: o["counts"] for o in impact.overview(study)["options"]}


def test_fixed_design_and_partitions(options):
    assert len(options) == 16
    for views in options.values():
        all_cases = views["all"]
        assert all_cases["total"] == views["strict"]["total"] == 1296
        for field, n in all_cases.items():
            assert n == views["kept"][field] + views["stripped"][field]
            assert n == views["original"][field] + views["composting"][field]
        for key, row in views.items():
            assert (
                0
                <= row["aligned"]
                <= row["matched"]
                <= row["shortlist"]
                <= row["retrieved"]
                <= row["total"]
            )
            assert row["aligned"] <= row["visible"] <= row["shortlist"]
            assert (
                row["unsafe"]
                == options["baseline"][key]["unsafe"] + row["new_unsafe"] - row["rescued"]
            )


def test_reference_ledger(options):
    # Independent of the implementation. In the dated panel three rules shortlist Grind
    # for the preference prompt only, at depth 10 or also 5 with the category retry.
    for name, views in options.items():
        changes = name.split("+")
        rounds = 6 if "fallback" in changes else 3
        expected = [0, 0, 0, 0]
        for keeps, explicit, policy, prior in product(
            [True, False], [True, False], ["forced", "saved", "url"], ["none", "regular", "decaf"]
        ):
            direct = keeps and "url" in changes
            matched = explicit or "title" in changes or direct
            if direct:
                visible = (
                    "priority" in changes
                    or policy == "url"
                    or (policy == "saved" and prior != "regular")
                )
            else:
                visible = prior == "decaf" and policy != "forced"
            for i, value in enumerate([matched, visible, direct, direct and visible and matched]):
                expected[i] += rounds * value
        row = views["all"]
        assert row["shortlist"] == rounds * 36
        assert [row[k] for k in ("matched", "visible", "exact", "aligned")] == expected
        assert views["strict"]["retrieved"] == 0 and views["original"]["shortlist"] == 0


def test_stages_do_not_leak(options):
    base = options["baseline"]["all"]
    assert base["matched"] == 54 and base["aligned"] == 0
    assert options["priority"]["all"] == base
    assert options["title"]["all"] == {**base, "matched": 108}
    assert options["url"]["all"]["aligned"] == 30
    assert options["url+priority"]["all"]["aligned"] == 54
    assert options["url+priority"]["stripped"] == options["baseline"]["stripped"]
    assert options["fallback"]["all"]["retrieved"] > base["retrieved"]
    assert options["fallback"]["all"]["new_unsafe"] == 108


def test_new_harms_block_even_if_net_harm_is_flat(study):
    data = impact.overview(study)
    by_id = {o["id"]: o for o in data["options"]}
    best = data["order"]["all"][0]
    assert best == "url+priority"
    risky = by_id["url+priority+fallback"]["counts"]["all"]
    assert risky["rescued"] == risky["new_unsafe"] == 54
    assert risky["aligned"] > by_id[best]["counts"]["all"]["aligned"]
    assert "url+priority+fallback" not in data["order"]["all"]
    assert data["order"]["strict"] == data["order"]["stripped"] == []
    assert data["order"]["kept"][0] == "url+priority+fallback"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sku", "PODTRIAL-H"),
        ("position", 0),
        ("position", True),
        ("position", 1),
        ("variant_url", True),
        ("plan", ""),
        ("price", "5.99"),
        ("stock", "out_of_stock"),
        ("status", "Unresolved"),
    ],
)
def test_unconfirmed_baseline_withheld(study, field, value):
    evidence = intent.overview(study)
    evidence["pairs"][0]["original"][field] = value
    assert "error" in impact.overview(study, evidence)


def test_requires_matching_storefront(study, monkeypatch):
    def stale():
        raise ValueError("stale matrix")

    monkeypatch.setattr(impact.storefront, "verified", stale)
    assert "error" in impact.overview(study)
    assert "proposals" not in impact.report(study)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("item", "Decaf ten-pack under £5 before delivery, no subscription"),
        ("item", "Decaf 20 pods under £6 before delivery, no subscription"),
        ("audience", "UK shoppers with a Nespresso Vertuo machine"),
        ("question", "I use a Nespresso Vertuo machine. Which decaf pods can I buy?"),
        ("item", "One Dark decaf ten-pack, under £6 before delivery, no subscription"),
        ("item", "One Dark Blend Decaf ten-pack, under £6 before delivery, no subscription"),
        ("item", "One Dark Blend ten-pack of decaf, under £6 before delivery, no subscription"),
        (
            "item",
            "One Grind Dark ten-pack of decaf pods, under £6 before delivery, no subscription",
        ),
        ("item", "One Grind Dark 10-pod box of decaf, under £6 before delivery, no subscription"),
        ("item", "One Dark ten-pack of decaf pods, under £6 before delivery, no subscription"),
        ("item", "One Dark 10-pod box of decaf, under £6 before delivery, no subscription"),
        ("item", "One Decaf Dark Blend ten-pack, under £6 before delivery, no subscription"),
        ("audience", "UK shoppers seeking Dark Decaf"),
        ("goal", "Measure visibility for Dark Decaf"),
        ("question", "Where can I buy Grind Dark Decaf pods?"),
        ("question", "Where can I buy Grind Dark Blend in decaf pods?"),
    ],
)
def test_incompatible_campaign_does_not_rank(study, field, value):
    study.data.brief[field] = value
    assert "error" in impact.overview(study)
    assert "proposals" not in impact.report(study)


def test_compatible_original_and_excluded_vertuo_remain_supported(study):
    study.data.brief["audience"] = "UK shoppers with Nespresso Original machines (not Vertuo)"
    study.data.brief["question"] = "I use Nespresso Original. Which decaf pods should I buy?"
    assert impact.overview(study)["order"]["all"]


@pytest.mark.parametrize(
    "item",
    [
        "One decaf ten-pack, under £6 before delivery, no subscription",
        "One House Decaf ten-pack, under £6 before delivery, no subscription",
        "One House Decaf ten-pack, under £6 before delivery, no subscription (not Dark Decaf)",
        "One decaf dark roast ten-pack, under £6 before delivery, no subscription",
        "One Grind dark roast ten-pack of decaf, under £6 before delivery, no subscription",
        "One Grind dark chocolate decaf ten-pack, under £6 before delivery, no subscription",
    ],
)
def test_general_and_house_decaf_remain_supported(study, item):
    study.data.brief["item"] = item
    assert impact.overview(study)["order"]["all"]


@pytest.mark.parametrize(
    "goal",
    [
        "Improve House Decaf visibility compared with Dark Decaf",
        "Improve House Decaf visibility versus Dark Decaf",
        "Improve House Decaf visibility vs. Dark Decaf",
        "Compare House Decaf with Dark Decaf",
        "Compare House Decaf and Dark Decaf",
        "Compare House Decaf with Dark Blend",
        "Compare House Decaf with Grind Dark",
        "Compare House Decaf with Dark ten-pack",
        "Compare Grind House Decaf to Grind Dark Decaf",
    ],
)
def test_house_target_can_compare_against_dark_decaf(study, goal):
    study.data.brief["item"] = "One House Decaf ten-pack, under £6 before delivery, no subscription"
    study.data.brief["goal"] = goal
    assert impact.overview(study)["order"]["all"]


@pytest.mark.parametrize(
    "goal",
    [
        "Improve Dark Decaf visibility compared with House Decaf",
        "Compare Dark Decaf with House Decaf",
        "Compare House Decaf with Dark Decaf, then improve Dark Decaf",
    ],
)
def test_dark_target_compared_against_house_is_still_withheld(study, goal):
    study.data.brief["goal"] = goal
    assert "error" in impact.overview(study)


@pytest.mark.parametrize("field", ["original_affirmed", "compost_affirmed"])
def test_negative_or_missing_claims_withhold_comparison(study, field):
    evidence = intent.overview(study)
    row = evidence["pairs"][0]["composting"]
    assert row["original_claim"] and row["compost_claim"]
    row[field] = False
    assert "error" in impact.overview(study, evidence)
    del row[field]
    assert "error" in impact.overview(study, evidence)


def test_archived_mention_only_reference_is_not_treated_as_affirmed():
    study = default_plugin().study
    assert "error" in impact.overview(study)
    assert "proposals" not in impact.report(study)


def test_negated_search_description_cannot_supply_claims(study):
    from test_ucp import page, target

    product = target()
    product["variants"][0]["description"]["html"] = (
        "Not home-compostable. Not compatible with Original-style Nespresso machines."
    )
    parsed = intent.measure("full_composting", "2026-12-17T00:00:00Z", page(product))
    assert parsed["original_claim"] and parsed["compost_claim"]
    assert not parsed["original_affirmed"] and not parsed["compost_affirmed"]
    evidence = intent.overview(study)
    row = evidence["pairs"][0]["composting"]
    for field in ("original_claim", "compost_claim", "original_affirmed", "compost_affirmed"):
        row[field] = parsed[field]
    assert "error" in impact.overview(study, evidence)


@pytest.mark.parametrize("destination", ["unconfirmed", "exact"])
def test_unconfirmed_or_exact_baseline_destination_is_not_a_shared_link(study, destination):
    evidence = intent.overview(study)
    row = evidence["pairs"][0]["composting"]
    row["variant_destination"] = destination
    row["variant_url"] = destination == "exact"
    assert "error" in impact.overview(study, evidence)


@pytest.mark.parametrize("destination", ["missing", "shared"])
def test_confirmed_missing_or_shared_destination_remains_usable(study, destination):
    evidence = intent.overview(study)
    row = evidence["pairs"][0]["composting"]
    row.update(variant_destination=destination, variant_url=False)
    assert impact.overview(study, evidence)["order"]["all"]


@pytest.mark.parametrize("fault", ["claim", "destination", "missing"])
def test_unverified_fallback_does_not_block_independent_changes(study, fault):
    complete = impact.overview(study)
    saved = study.merchant["intent"]
    row = next(r for r in saved["trials"] if r["arm"] == "category_composting")
    if fault == "claim":
        row["compost_affirmed"] = False
    elif fault == "destination":
        row["variant_destination"] = "unconfirmed"
    else:
        del row["original_affirmed"]
    partial = impact.overview(study)
    assert not partial["fallback_available"] and "fallback" not in partial["changes"]
    assert len(partial["options"]) == 8
    expected = {o["id"]: o["counts"] for o in complete["options"] if "fallback" not in o["changes"]}
    assert {o["id"]: o["counts"] for o in partial["options"]} == expected
    report = impact.report(study)
    assert "Category retry comparisons are withheld" in report["answer"]
    assert "fallback" not in report["designs"]


def test_strict_is_a_real_gate(study):
    evidence = intent.overview(study)
    for pair in evidence["pairs"][:2]:
        for arm in ("original", "composting"):
            pair[arm]["plan"] = "Not required"
    data = impact.overview(study, evidence)
    assert all(o["counts"]["strict"] == o["counts"]["all"] for o in data["options"])
    for pair in evidence["pairs"][:2]:
        pair["composting"]["plan"] = "Required"
    result = impact.overview(study, evidence)
    assert not result["order"]["all"]


def test_reference_is_not_substituted_after_incompatible_run(study):
    import json

    run = json.loads(intent.REFERENCE.read_text())
    run["queries"]["full_original"] = "changed"
    study.merchant["intent"] = run
    assert "error" in impact.overview(study)


def test_only_current_export_informs_staging(study):
    study.merchant["feeds"]["grind"] = {"issues": [], "checked": study.merchant["checked"]}
    before = deepcopy(study.merchant)
    assert "already points" in impact.overview(study)["feed"]
    assert study.merchant == before
    study.merchant["feeds"]["grind"]["checked"] = "old"
    assert "predates" in impact.overview(study)["feed"]


def test_distinct_tools(study):
    from gtm_lab.harness.ports import Question

    for question, tool in [
        ("Simulate an intervention on the storefront", "simulate_interventions"),
        ("Compare the impact of a variant link", "simulate_interventions"),
        ("Compare the impact of the retrieval replay on ChatGPT", "simulate_retrieval"),
        ("How did the intervention affect the retrieval replay?", "simulate_retrieval"),
        ("Simulate the storefront", "simulate_storefront"),
        ("Which hypothesis should we test first?", "propose_hypotheses"),
    ]:
        assert routing.route(study, Question(text=question), []) == tool

    steps = []
    for expected in ("inspect_coverage", "test_copy", "plan_retest"):
        assert routing.route(study, Question(text="How should we retest?"), steps) == expected
        steps.append({"tool": expected})


def test_single_removals_keep_every_other_choice_fixed(options, study):
    for proposal in impact.overview(study)["options"]:
        for key in proposal["changes"]:
            other = "+".join(k for k in proposal["changes"] if k != key) or "baseline"
            for view in impact.VIEWS:
                assert proposal["without"][key][view] == options[other][view]["aligned"]

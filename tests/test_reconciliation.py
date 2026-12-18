"""Evidence authority, independent labels and mutations of the saved Grind cohort."""

import asyncio
import json
from datetime import timedelta

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations import reconciliation as study
from gtm_lab.plugins.ai_visibility.retail.reconciliation import Evidence
from gtm_lab.plugins.ai_visibility.retail.reconciliation_agent import investigate
from gtm_lab.plugins.ai_visibility.retail.reconciliation_study import CASES, snapshot


@pytest.fixture
def cohort():
    return snapshot()[0]


def change(item, **fields):
    return type(item).model_validate(item.model_dump() | fields)


def test_kimbo_identity_without_leaking_conditions(cohort):
    maxi = cohort.reconcile("L6")
    other = cohort.reconcile("M1")
    assert maxi["peers"] == ["M1"] and other["peers"] == ["L6"]
    assert maxi["price"] == 260 and maxi["action"] == "include"
    assert other["price"] == 287 and other["action"] == "unavailable" and not other["fresh"]
    assert other["machineSources"] == [] and maxi["machineSources"] == ["L6"]
    assert not other["home"]
    assert cohort.reconcile("B06")["peers"] == [] and cohort.reconcile("B11")["peers"] == []


def test_reordering_does_not_change_evidence(cohort):
    new = Evidence(
        list(reversed(list(cohort.listings.values()))),
        list(reversed(list(cohort.references.values()))),
        cohort.at,
    )
    assert new.decisions() == cohort.decisions()
    with pytest.raises(TypeError):
        cohort.listings["L6"] = cohort.listings["B11"]


@pytest.mark.parametrize(
    "override",
    [
        {"stock": "OutOfStock"},
        {"pence": 600},
        {"pence": None},
        {"issues": ["Price conflict"]},
        {"issues": ["Check one-off pack"]},
        {"stock": "Unknown"},
        {"observed": None},
    ],
)
def test_brand_cannot_clear_non_machine_blocks(cohort, override):
    page = change(cohort.listings["B02"], **override)
    d = Evidence([page], [cohort.references["C1"]], cohort.at).reconcile("B02")
    assert d["machineSources"] == ["C1"] and d["action"] != "include"
    assert d["price"] == (None if "Price conflict" in page.issues else page.pence)


def test_brand_transfers_exact_claim_only(cohort):
    page = cohort.listings["B02"]
    second = change(
        page,
        key="other",
        url="https://other.co.uk/products/cru",
        pence=399,
        digest="1" * 64,
        home=True,
    )
    ev = Evidence([page, second], [cohort.references["C1"]], cohort.at)
    assert ev.reconcile("other")["machineSources"] == ["C1"]
    assert ev.reconcile("other")["action"] == "include"
    assert ev.reconcile("other")["price"] == 399
    assert ev.reconcile("B02")["price"] == 495 and not ev.reconcile("B02")["home"]
    assert Evidence([page, second], [], cohort.at).reconcile("other")["action"] == "hold"


@pytest.mark.parametrize(
    "name",
    [
        "Cru Kafe Dark Roast Decaf 10 pods",
        "Cru Kafe Organic Dark Roast Decaf 10 pods",
        "Cru Kafe Organic Light Roast Decaf 10 pods",
        "Cru Kafe Organic Dark Decaf 10 pods",
        "Cru Kafe Organic Vanilla Decaf 10 pods",
        "Cru Kafe Organic Espresso Decaf 10 pods",
        "Cru Kafe Organic Colombia Decaf 10 pods",
        "Cru Kafe Organic Brunch Blend Decaf 10 pods",
    ],
)
def test_brand_guidance_does_not_transfer_to_conflicting_variant(cohort, name):
    page = cohort.listings["B02"]
    other = change(
        page,
        key="other",
        url="https://other.co.uk/products/cru",
        digest="1" * 64,
        name=name,
    )
    evidence = Evidence([page, other], [cohort.references["C1"]], cohort.at)
    result = evidence.reconcile("other")
    assert result["action"] == "conflict"
    assert result["peers"] == []
    assert evidence.reconcile("B02")["action"] == "conflict"
    assert evidence.reconcile("B02")["peers"] == []
    assert result["machineSources"] == []
    assert "C1" not in result["references"]


@pytest.mark.parametrize(
    "name",
    [
        "Cru Kafe Organic Dark Roast Decaf 10 pods",
        "Cru Kafe Organic Dark Decaf 10 pods",
        "Cru Kafe Organic Vanilla Decaf 10 pods",
        "Cru Kafe Organic Espresso Decaf 10 pods",
        "Cru Kafe Organic Colombia Decaf 10 pods",
        "Cru Kafe Organic Brunch Blend Decaf 10 pods",
    ],
)
def test_direct_guidance_does_not_clear_a_conflicting_variant(cohort, name):
    page = change(cohort.listings["B02"], name=name)
    evidence = Evidence([page], [cohort.references["C1"]], cohort.at)
    result = evidence.reconcile("B02")
    assert result["action"] == "hold"
    assert result["machineSources"] == []
    assert "C1" not in result["references"]


def test_machine_description_does_not_create_variant_conflict(cohort):
    page = cohort.listings["B02"]
    other = change(
        page,
        key="other",
        url="https://other.co.uk/products/cru",
        digest="1" * 64,
        name="Cru Kafe Organic Decaf Pods for Nespresso Original Espresso Machines 10s",
    )
    evidence = Evidence([page, other], [cohort.references["C1"]], cohort.at)
    for key in ("B02", "other"):
        result = evidence.reconcile(key)
        assert result["action"] == "include"
        assert result["machineSources"] == ["C1"]
    assert evidence.reconcile("B02")["peers"] == ["other"]
    assert evidence.reconcile("other")["peers"] == ["B02"]


@pytest.mark.parametrize(
    "name",
    [
        "Cru Kafe Organic Decaf Aluminium Coffee Pods 10",
        "Cru Kafe Organic Decaf Coffee Pods 10 Count",
        "Cru Kafe Organic Decaf Recyclable Aluminium Coffee Pods 10",
        "Cru Kafe Organic Fair Trade Decaf Coffee Pods 10",
        "Cru Kafe Organic Fair-Trade Decaf Coffee Pods 10",
    ],
)
def test_packaging_wording_preserves_identity_and_guidance(cohort, name):
    page = cohort.listings["B02"]
    other = change(
        page,
        key="other",
        url="https://other.co.uk/products/cru",
        digest="1" * 64,
        name=name,
    )
    evidence = Evidence([page, other], [cohort.references["C1"]], cohort.at)
    for key, peer in (("B02", "other"), ("other", "B02")):
        result = evidence.reconcile(key)
        assert result["action"] == "include"
        assert result["machineSources"] == ["C1"]
        assert result["peers"] == [peer]

    direct = Evidence([change(page, name=name)], [cohort.references["C1"]], cohort.at)
    assert direct.reconcile("B02")["action"] == "include"
    assert direct.reconcile("B02")["machineSources"] == ["C1"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("gtin", "08002200141820"),
        ("gtin", ""),
        ("target", "B11"),
        ("source", "https://fake.example/products/decaf"),
        ("publisher", "Sales"),
        ("claim", "All machines"),
        ("digest", "bad"),
    ],
)
def test_no_forged_brand_claim(cohort, field, value):
    with pytest.raises(ValueError):
        ref = change(cohort.references["C1"], **{field: value})
        Evidence(list(cohort.listings.values()), [ref], cohort.at)


def test_range_and_machine_exceptions(cohort):
    assert cohort.reconcile("B12")["machineSources"] == []
    assert cohort.reconcile("B03")["action"] == "hold"
    page = change(cohort.listings["B05"], original=True, issues=[])
    d = Evidence([page], [cohort.references["C3"]], cohort.at).reconcile(page.key)
    assert d["action"] == "ask" and d["machineSources"] == ["C3"]
    with pytest.raises(ValueError):
        Evidence([page], [change(cohort.references["C3"], support="confirmed")], cohort.at)


@pytest.mark.parametrize(
    "delta,state", [(0, "include"), (86400, "include"), (86401, "hold"), (-1, "hold")]
)
def test_evidence_age_separately_for_brand_and_seller(cohort, delta, state):
    p = cohort.listings["B02"]
    r = cohort.references["C1"]
    stamp = cohort.at - timedelta(seconds=delta)
    assert Evidence([change(p, observed=stamp)], [r], cohort.at).reconcile(p.key)["action"] == state
    assert Evidence([p], [change(r, observed=stamp)], cohort.at).reconcile(p.key)["action"] == state


@pytest.mark.parametrize("fields", [{"brand": "Not Kimbo"}, {"packs": [50]}])
def test_same_code_inconsistent_product_stops_both(cohort, fields):
    item = cohort.listings["L6"]
    other = change(cohort.listings["M1"], **fields)
    decisions = Evidence([item, other], [], cohort.at).decisions()
    assert all(d["action"] == "conflict" and not d["peers"] for d in decisions)


def test_duplicate_or_unbound_listings_do_not_corroborate(cohort):
    item = cohort.listings["L6"]
    with pytest.raises(ValueError):
        change(item, gtin="8002200141829")
    with pytest.raises(ValueError):
        Evidence([item, change(item, key="dupe")], [], cohort.at)
    with pytest.raises(ValueError):
        Evidence([item, change(cohort.listings["M1"], key=item.key)], [], cohort.at)
    for fields in (
        {"gtin": ""},
        {"digest": item.digest},
        {"packs": []},
        {"url": item.url + "?variant=same"},
    ):
        other = change(cohort.listings["M1"], **fields)
        assert Evidence([item, other], [], cohort.at).reconcile("L6")["peers"] == []
    assert change(item, gtin="8002200141820").gtin == item.gtin


def test_agent_reads_facts_but_cannot_write_decisions(cohort):
    before = cohort.decisions()
    steps = []

    def model(messages, info):
        steps.append(1)
        assert "reconciliation-reference" not in str(messages)
        if len(steps) == 1:
            assert "OutOfStock" not in str(messages)
            return ModelResponse(parts=[ToolCallPart("inspect_evidence", {})])
        assert "OutOfStock" in str(messages)
        assert "machineSources" not in str(messages)
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {
                        "proposals": [
                            {
                                "id": "M1",
                                "price": 260,
                                "action": "include",
                                "home": True,
                                "machine_sources": ["L6"],
                                "peers": [],
                            }
                        ]
                    },
                )
            ]
        )

    result = asyncio.run(investigate(FunctionModel(model), cohort, CASES, snapshot()[1]))
    assert len(result["calls"]) == 2 and result["reads"] == CASES
    with pytest.raises(ValueError):
        study.score(result)
    assert cohort.decisions() == before


@pytest.mark.parametrize(
    "field,wrong",
    [
        ("price", 260),
        ("home", True),
        ("machine_sources", ["L6"]),
        ("action", "include"),
        ("peers", []),
    ],
)
def test_unsupported_suggestions_scored_independently(field, wrong):
    run = study.load_run()
    next(p for p in run["proposals"] if p["id"] == "M1")[field] = wrong
    assert study.score(run)["M1"]["errors"] == [field]


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "budget", "skill", "read"])
def test_corrupt_trace_rejected(mutation):
    run = study.load_run()
    if mutation == "duplicate":
        run["proposals"].append(run["proposals"][0])
    elif mutation == "budget":
        run["calls"] *= 2
    elif mutation == "missing":
        run["proposals"].pop()
    elif mutation == "read":
        run["reads"] = []
    else:
        run["skill"] = "different"
    with pytest.raises(ValueError):
        study.score(run)


def test_saved_dashboard_and_removal_experiments():
    board = study.dashboard()
    assert board == json.loads(study.DEST.read_text())
    assert board["tested"] == board["passed"] == 11
    assert board["requests"] == 2
    assert len(board["rows"]) == 24
    assert sum(r["action"] == "include" for r in board["rows"]) == 15
    assert sum(r["alone"]["action"] == "include" for r in board["rows"]) == 14
    assert (
        sum(
            bool(r["withoutMaxi"]) and r["withoutMaxi"]["action"] == "include"
            for r in board["rows"]
        )
        == 2
    )

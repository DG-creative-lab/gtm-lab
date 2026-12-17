"""Continuation invariants using independent shop facts and sealed observations."""

import asyncio
import json
from datetime import datetime, timedelta

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations import verification as study
from gtm_lab.plugins.ai_visibility.retail import compatibility as co
from gtm_lab.plugins.ai_visibility.retail import verification as v
from gtm_lab.plugins.ai_visibility.validation import digest

CRU = "05060399772518"
CLAIM = "Our aluminium pods fit all Nespresso® Original machines."


def brand(code="5060399772518", claim=CLAIM):
    info = {
        "handle": "decaf",
        "title": "Organic Decaf",
        "variants": [{"name": "Organic Decaf - 10 Pods", "barcode": code}],
    }
    product = {"@type": "Product", "@id": "/products/decaf#product"}
    return f'<script>var productInfo = {json.dumps(info)}</script><script type="application/ld+json">{json.dumps(product)}</script><p>{claim}</p>'


def test_agent_sees_only_released_facts_and_is_bounded_on_failures():
    calls = []

    def reader(url):
        calls.append(url)
        if url == co.ROUTES[CRU].url:
            return brand()
        raise TimeoutError("private failure")

    s = v.Session(reader)
    initial = s.base.copy()

    def model(messages, info):
        assert "retail_reference" not in str(messages) and "private failure" not in str(messages)
        if not s.events:
            assert CLAIM not in str(messages)
        if s.pending():
            return ModelResponse(parts=[ToolCallPart("verify_batch", s.suggest())])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {
                        "selected_ids": ["C1", "L2", "C2", "unknown", "C1"],
                        "limitations": "Timeouts",
                    },
                )
            ]
        )

    run = asyncio.run(
        v.investigate(FunctionModel(model), s, now=datetime.fromisoformat(s.base["finished"]))
    )
    assert run["status"] == "complete" and len(run["calls"]) == 4
    assert len(set(calls)) == len(calls) == 16
    assert run["report"]["unsupported"] == ["C2", "L2", "unknown"]
    assert run["report"]["verified"] == 7 and run["report"]["inspected"] == 12
    assert s.base == initial == v.baseline()
    assert "error" in s.verify_batch([], [], "again")
    assert len(calls) == 16


@pytest.mark.parametrize("bad", ["L5", "L1", "C1", "https://example.com", "L0"])
def test_invalid_batch_spends_nothing(bad):
    s = v.Session(lambda url: pytest.fail("IO before validation"))
    assert "error" in s.verify_batch(
        ["L1", "L2", "L3", bad], ["C1", "C2"] if bad != "L5" else ["C1"], "attempt"
    )
    assert not s.events and len(s.pending()) == 16


@pytest.mark.parametrize(
    "claim",
    [
        "Nespresso compatible",
        "Original Blend",
        CLAIM + " Not compatible with Nespresso Original.",
        CLAIM + " Nespresso Original machines are not supported.",
        CLAIM + " Except Maestria.",
    ],
)
def test_ambiguous_contradictory_or_qualified_claims_stay_held(claim):
    s = v.Session()
    assert co.check(s.base["pages"][s.items["C1"]], brand(claim=claim))["support"] != "confirmed"


@pytest.mark.parametrize(
    "mutation", ["wrong_code", "brand", "blend", "pack", "source", "duplicate"]
)
def test_exact_variant_required_for_machine_support(mutation):
    s = v.Session()
    p = s.base["pages"][s.items["C1"]]
    html = brand()
    if mutation == "wrong_code":
        html = brand("5060313403009")
    if mutation == "brand":
        p["brand"] = "Different"
    if mutation == "blend":
        p["name"] = "A different Decaf capsule"
    if mutation == "pack":
        p["packs"] = [20]
    if mutation == "source":
        html = html.replace("/products/decaf", "/products/other")
    if mutation == "duplicate":
        html += html
    if mutation in ("source", "duplicate"):
        with pytest.raises(ValueError):
            co.check(p, html)
    else:
        assert co.check(p, html)["support"] == "held"


def test_extra_evidence_never_repairs_price_or_transfers_home_claim():
    s = v.Session()
    p = s.base["pages"][s.items["C1"]]
    p["issues"].append("Price conflict")
    s.checks["C1"] = co.check(p, brand(claim=CLAIM + " Home compostable. Now £1."))
    assert s.finding("C1")["issues"] == ["Price conflict"]
    assert s.report(["C1"])["verified"] == 6
    assert not p["home"] and p["pence"] == 495


@pytest.mark.parametrize(
    "kind",
    ["swap", "duplicate", "missing", "decision", "stale", "override", "other_shop", "future"],
)
def test_replay_rejects_mutations(kind):
    r = json.loads(study.DATA.read_text())
    if kind == "swap":
        r["checks"]["C1"] = r["checks"]["C3"]
    if kind == "duplicate":
        r["batches"][1]["listings"][1] = "L1"
    if kind == "missing":
        del r["pages"]["L2"]
    if kind == "decision":
        r["selected"].append("C4")
    if kind == "stale":
        r["started"] = "2027-12-19T00:00:00+00:00"
    if kind == "override":
        r["checks"]["C3"]["support"] = "confirmed"
    if kind == "other_shop":
        r["pages"]["L4"]["url"] = r["pages"]["L2"]["url"]
    if kind == "future":
        r["started"] = "2025-12-19T00:00:00+00:00"
    with pytest.raises(ValueError):
        study.replay(r, "live")


def test_guidance_reacts_to_seller_evidence_and_ignores_hidden_future_pages():
    s = v.Session(lambda url: pytest.fail("rank must not read"))
    initial = s.suggest()
    assert "L2" in initial["listings"]
    for o in s.base["coverage"]["offers"]:
        o["state"] = "Verified" if o["shop"] == "waitrose" else "Held"
    assert "L2" not in s.suggest()["listings"]


def test_freshness_and_parent_validation(tmp_path):
    parent = v.baseline()
    when = datetime.fromisoformat(parent["finished"])
    assert v.fresh(parent, when + timedelta(days=1))
    assert not v.fresh(parent, when + timedelta(days=1, seconds=1))
    parent["coverage"]["offers"][0]["state"] = "Uninspected"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(parent))
    with pytest.raises(ValueError):
        v.Session(previous=path)


def test_study_keeps_ordering_and_admission_separate():
    data = study.dashboard()
    # Pin the complete verification.json report reviewed in 1b815ad.
    assert digest(data) == "a81d11a8e956f10471b02d222ffd6a326e13a143c6070a4bd942421cafc81b70"
    assert [data[k] for k in ("before", "after", "held", "inspected")] == [6, 15, 8, 23]
    assert [o["verified"] for o in data["sources"]] == [2, 13, 0]
    for k, expected in (("live", [2, 6, 9]), ("catalogue", [2, 6, 9]), ("guided", [4, 7, 9])):
        assert [b["total"] for b in data["orders"][k]] == expected
    assert "L10" in data["orders"]["live"][2]["listings"]
    assert "L10" in data["orders"]["guided"][1]["listings"]
    assert [data["rows"][f"C{i}"]["source"]["support"] for i in range(1, 6)] == [
        "confirmed",
        "held",
        "conditional",
        "conditional",
        "range",
    ]

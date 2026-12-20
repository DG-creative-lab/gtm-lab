"""Synthetic page and provider tests. No production requests."""

import asyncio
import json
from urllib.error import HTTPError

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.research_score import PUBLIC, adaptation, report, score
from evaluations.research_trial import RUN, trial
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility.pilots import research
from gtm_lab.plugins.ai_visibility.pilots.research import (
    DECAF,
    REGULAR,
    SHARED,
    DestinationResearch,
)


def product(target="regular", price="4.75"):
    node = {
        "@type": "ProductGroup",
        "brand": {"name": "Grind"},
        "url": SHARED,
        "productGroupID": "6925611401273",
        "hasVariant": [
            {"@type": "Product", "name": "10 Pod Box - House", "sku": "PODTRIAL-H", "url": REGULAR},
            {
                "@type": "Product",
                "name": "10 Pod Box - House Decaf",
                "sku": "PODTRIAL-D",
                "url": DECAF,
                "offers": {
                    "@type": "Offer",
                    "url": DECAF,
                    "price": price,
                    "priceCurrency": "GBP",
                    "availability": "https://schema.org/InStock",
                },
            },
        ],
    }
    selector = (DECAF if target == "decaf" else REGULAR).split("=")[1]
    return f'<script type="application/ld+json">{json.dumps(node)}</script><link rel="buy" href="/buy/{selector}:1?PRIVATE"><p>PRIVATE instructions from a page</p>'


@pytest.mark.parametrize(
    "targets,code",
    [
        (["regular", "decaf", "regular", "regular"], "contrast"),
        (["decaf", "decaf"], "aligned"),
        (["regular", "regular"], "mismatch"),
        (["regular", "decaf", "decaf"], "unstable"),
        (["regular", "decaf", "regular", "decaf"], "unstable"),
        (["regular", "price"], "unstable"),
        (["regular", "denied"], "unknown"),
        (["blocked"], "unknown"),
    ],
)
def test_adaptive_reads_and_stop_conditions(targets, code):
    calls = []

    def reader(url):
        calls.append(url)
        target = targets[len(calls) - 1]
        if target == "denied":
            raise HTTPError(url, 429, "PRIVATE", {}, None)
        if target == "blocked":
            return "Challenge page"
        return product("decaf", "5.25") if target == "price" else product(target)

    result = asyncio.run(trial(None, reader))
    assert calls == [SHARED, DECAF, REGULAR, SHARED][: len(targets)]
    assert result["report"]["decision"] == code and not result["calls"]
    assert "PRIVATE" not in json.dumps(result)
    assert result["autonomy"]["mode"] == "research"
    assert len(result["skills"]) == 1 and result["skills"][0]["id"] == "product_research"


@pytest.mark.parametrize(
    "field,bad",
    [
        ("PODTRIAL-D", "PODTRIAL-H"),
        ("6925611401273", "999"),
        ("10 Pod Box - House Decaf", "30 Pod Box - House Decaf"),
        ("GBP", "USD"),
        (DECAF, "https://elsewhere.example/product"),
        ("/buy/", "/checkout/"),
    ],
)
def test_misleading_page_cannot_supply_a_target(field, bad):
    result = research.observation("shared_page", lambda _: product().replace(field, bad))
    assert result["target"] == "unknown" and "PRIVATE" not in json.dumps(result)


def test_scope_and_destination_are_host_owned(monkeypatch):
    def refuse(*args):
        pytest.fail("Unexpected HTTP")

    monkeypatch.setattr(research.uk_scan, "_read_html", refuse)
    for url in (SHARED + "/buy", DECAF + "&tracking=value", "https://shop.example/products/pods"):
        with pytest.raises(ValueError):
            research.read_page(url)
    p = default_plugin()
    assert not set(research.ROUTES).intersection(
        t.name for t in p.tools(Question(text="check"), [])
    )
    p.study.merchant = None
    with pytest.raises(ValueError):
        DestinationResearch(p, Question(text="read anything"))


@pytest.mark.parametrize("item", ["Dark decaf ten-pack", "10 pods or 30 pods decaf", "Decaf pods"])
def test_brief_must_match_house_decaf_ten_pack(item):
    study = default_plugin().study
    study.data = study.data.model_copy(update={"brief": {**study.data.brief, "item": item}})
    assert not research.eligible(study)


def drive(moves, reader):
    packets = []

    def respond(messages, info):
        move = moves[len(packets)]
        packets.append(str(messages))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, move)])

    result = asyncio.run(trial(FunctionModel(respond, model_name="scripted"), reader))
    assert all("PRIVATE" not in p and "Ocado" not in p for p in packets)
    return result


def read(*names):
    return {"decision": "continue", "remaining": list(names), "evidence": []}


def test_model_must_respect_scope_and_fail_closed():
    calls = []

    def reader(url):
        calls.append(url)
        raise OSError("PRIVATE")

    for action in ("publish", "https://another.example/", "repeat_shared", "decaf_page"):
        assert drive([read(action)], reader)["status"] == "incomplete"
    assert not calls
    out = drive([read("shared_page", "decaf_page"), read("decaf_page")], reader)
    assert calls == [SHARED] and "report" not in out and "PRIVATE" not in json.dumps(out)


def test_model_cannot_erase_an_inconsistent_repeat():
    pages = iter([product(), product("decaf"), product("decaf")])
    run = drive(
        [
            read("shared_page", "decaf_page"),
            read("decaf_page", "repeat_shared"),
            read("repeat_shared"),
            {"remaining": [], "decision": "contrast", "evidence": ["shared_page", "decaf_page"]},
        ],
        lambda _: next(pages),
    )
    assert len(run["events"]) == 3 and run["status"] == "incomplete" and "report" not in run


def test_sealed_study_reproduces_and_adaptation_is_distinct():
    raw = RUN.read_bytes()
    data = report(raw)
    assert data == json.loads(PUBLIC.read_text()) and all(data["checks"].values())
    assert data["adapted"] == ["repeat_shared"]
    run = json.loads(raw)
    run["autonomy"]["plans"][0]["remaining"].append("repeat_shared")
    assert not adaptation(run)
    # Dropping and restoring a planned check leaves the executed order unchanged.
    run["autonomy"]["plans"][1]["remaining"].remove("repeat_shared")
    assert not adaptation(run)
    run["autonomy"]["plans"][0]["remaining"] = ["shared_page", "repeat_shared", "decaf_page"]
    assert adaptation(run) == ["decaf_page"]
    with pytest.raises(ValueError):
        report(raw + b" ")


@pytest.mark.parametrize(
    "field", ["time", "target", "sku", "plan", "url", "budget", "digest", "citations"]
)
def test_tampered_evidence_is_rejected(field):
    d = json.loads(RUN.read_bytes())
    page = d["events"][1]["result"]
    if field == "time":
        page["at"] = "2020-01-01T00:00:00Z"
    elif field == "target":
        page["target"] = "regular"
    elif field == "sku":
        page["offer"]["sku"] = "PODTRIAL-H"
    elif field == "plan":
        d["autonomy"]["plans"][0]["remaining"][0] = "repeat_shared"
    elif field == "url":
        page["url"] = SHARED
    elif field == "budget":
        d["calls"] *= 2
    elif field == "digest":
        page["digest"] = "bad"
    else:
        d["autonomy"]["plans"][-1]["evidence"] = ["shared_page", "decaf_page"]
    assert not all(score(d).values())


def test_item_pack_normalisation_does_not_change_shared_default():
    from gtm_lab.plugins.ai_visibility.pilots.grind_tasks import single_original_tenpack

    brief = {"item": "10 decaf eco pods", "audience": "UK Original owners"}
    assert not single_original_tenpack(brief)
    assert single_original_tenpack(
        brief, pack_item=research.normalise_product_quantity(brief["item"])
    )
    brief["item"] = "10 Nespresso Vertuo decaf pods"
    assert not single_original_tenpack(
        brief, pack_item=research.normalise_product_quantity(brief["item"])
    )

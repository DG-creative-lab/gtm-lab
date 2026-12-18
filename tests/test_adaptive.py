"""Deterministic storefront and policy checks. No live reads or reference labels in tools."""

import asyncio
import json
from html import escape

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations import adaptive as audit
from evaluations.blind_score import BRIEF
from gtm_lab.plugins.ai_visibility.retail import adaptive
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, investigate

BRIEF2 = Brief.model_validate_json(BRIEF.with_name("blind-crisps.json").read_text())
SITE = "https://www.souschef.co.uk"
SHELF = SITE + "/collections/handmade-crisps"
START = SITE + "/search?q=crisps"
NEXT = SITE + "/search?page=2&q=crisps"


def card(n, size="125g", price="4.90", search=True):
    data = escape(
        json.dumps({"variant": 100 + n, "price": price, "title": f"Farm Crisps {n} {size}"})
    )
    tail = "?_pos=1" if search else ""
    return f'<div data-module="product-card" data-sku="P{n}" data-product-data="{data}"><a href="/products/item-{n}{tail}">item</a></div>'


def fixture(url):
    if url == START:
        return (
            '<title>Search for "crisps"</title>'
            f'<a href="{SHELF}">Shelf</a><a href="{NEXT}">More</a>'
            '<a href="https://other.example/collections/crisps">Untrusted</a>'
            '<a href="/collections/other">Other</a>'
            '<a href="/collections/other-crisps?user=1">Tracking</a>'
            + card(1)
            + card(2, "500g")
            + card(3, price="4.91")
        )
    if url == NEXT:
        return '<title>Search for "crisps"</title>' + card(1) + card(4, "")
    if url == SHELF:
        return (
            f'<link rel="canonical" href="{url}"><link rel="next" href="{url}?page=2">'
            + card(1, search=False)
            + card(5, search=False)
        )
    assert url == SHELF + "?page=2"
    return f'<link rel="canonical" href="{url}">' + card(6, search=False)


def test_choice_is_from_observed_links_and_merges_without_duplicates():
    s = adaptive.Session(BRIEF2, search_reader=fixture)
    first = s.search_products("crisps")
    assert first["new_candidates"] == ["P1"]
    assert first["routes"] == {
        "route-1": {"source": "handmade-crisps", "page": 1},
        "route-2": {"source": "crisps", "page": 2},
    }
    second = s.search_products("route-1")
    assert second["overlap"] == 1 and second["new_candidates"] == ["P5"]
    assert s.search_products("route-3")["unread_candidates"] == ["P1", "P5", "P6"]
    assert "error" in s.search_products("route-2")
    assert len(s.searches) == 3


def test_unknown_size_survives_and_errors_never_increase_budget():
    urls = []

    def read(url):
        urls.append(url)
        return fixture(url)

    s = adaptive.Session(BRIEF2, search_reader=read)
    s.search_products("crisps")
    assert s.search_products("route-2")["new_candidates"] == ["P4"]
    assert "error" in s.search_products("route-2")
    assert "error" in s.search_products("route-1")
    assert urls == [START, NEXT]


def test_no_arbitrary_url_or_hidden_page_and_failed_attempts_count():
    def read(url):
        assert url == START
        raise TimeoutError()

    s = adaptive.Session(BRIEF2, search_reader=read)
    for q in [SHELF, "route-1", "crisps", "unknown"]:
        assert "error" in s.search_products(q)
    assert len(s.searches) == 3
    assert not s.hits and not s.routes
    c = adaptive.estimate(s.searches, {}, {})
    assert c["failed"] == 3 and c["inspection_fraction"] is c["market_recall"] is None


def test_cap_is_applied_before_inspection_and_estimation():
    def read(url):
        return '<title>Search for "crisps"</title>' + "".join(card(i) for i in range(20))

    s = adaptive.Session(BRIEF2, search_reader=read)
    assert len(s.search_products("crisps")["results"]) == 18
    assert "error" in s.inspect_products(["P18"])
    c = adaptive.estimate(s.searches, {"P0": {"issues": ["Timeout"]}}, {"P0": ["Timeout"]})
    assert c["withheld"] == 2 and len(c["unresolved"]) == 18 and c["checked"] == 0


def test_wrong_shelf_fails_closed():
    s = adaptive.Session(
        BRIEF2, search_reader=lambda u: fixture(u).replace('rel="canonical"', 'rel="alternate"')
    )
    s.search_products("crisps")
    assert "error" in s.search_products("route-1")
    assert "P5" not in s.hits


def partial_run():
    def read(url):
        assert url == SITE + "/products/item-5"
        name = "Farm Crisps 5 125g"
        schema = {
            "@type": "Product",
            "url": url,
            "name": name,
            "sku": "P5",
            "description": "Ingredients: Potatoes, salt",
            "offers": [
                {
                    "@type": "Offer",
                    "url": url,
                    "name": name,
                    "priceCurrency": "GBP",
                    "price": "4.90",
                    "availability": "https://schema.org/InStock",
                }
            ],
        }
        return f'<script type="application/ld+json">{json.dumps(schema)}</script>'

    def model(messages, info):
        if len(messages) == 1:
            assert "handmade-crisps" not in str(messages) + str(info.instructions)
        method, args = [
            ("search_products", {"query": "crisps"}),
            ("search_products", {"query": "route-1"}),
            ("inspect_products", {"ids": ["P5"]}),
            (info.output_tools[0].name, {"selected_ids": ["P5"], "limitations": "Partial"}),
        ][len(messages) // 2]
        return ModelResponse(parts=[ToolCallPart(method, args)])

    return asyncio.run(
        investigate(
            BRIEF2,
            FunctionModel(model),
            adaptive.Session(BRIEF2, search_reader=fixture, page_reader=read),
        )
    )


def test_agent_can_stop_early_and_report_partial_coverage():
    result = partial_run()
    assert result["status"] == "complete" and len(result["calls"]) == 4
    assert result["coverage"]["unresolved"] == ["P1"]
    assert result["coverage"]["supported"] == ["P5"]
    assert result["coverage"]["inspection_fraction"] == 0.5
    assert result["coverage"]["market_recall"] is None


@pytest.mark.parametrize(
    "change", ["coverage", "cards", "overlap", "route", "candidates", "budget"]
)
def test_detect_unfounded_success(change):
    run = partial_run()
    audit.validate(run)
    last = run["searches"][-1]
    if change == "coverage":
        run["coverage"]["market_recall"] = 1
    elif change == "cards":
        last["ids"].append("VE0029")
    elif change == "overlap":
        last["overlap"] = 500
    elif change == "route":
        last["query"] = "route-99"
    elif change == "candidates":
        last["candidates"].append("VE0029")
    else:
        run["searches"].extend([last, last])
    with pytest.raises(ValueError, match="exceeded the budget" if change == "budget" else None):
        audit.validate(run)


@pytest.mark.parametrize("change", ["inspections", "id", "unseen", "digest", "admission", "status"])
def test_adaptive_evidence_must_follow_inspections(change):
    run = partial_run()
    page = run["pages"]["P5"]
    if change == "inspections":
        run["inspections"].clear()
    elif change == "id":
        page["id"] = "P2"
    elif change == "unseen":
        run["pages"]["other"] = run["pages"].pop("P5")
        page["id"] = "other"
        run["inspections"] = [["other"]]
    elif change == "digest":
        del page["digest"]
    elif change == "admission":
        run["admission"] = {}
    else:
        run["status"] = "incomplete"
    with pytest.raises(ValueError):
        audit.validate(run)


@pytest.mark.parametrize(
    "change", ["duplicate", "empty", "search_digest", "page_digest", "malformed_batch"]
)
def test_malformed_audit_records_are_rejected(change):
    run = partial_run()
    if change == "duplicate":
        run["inspections"][0].append("P5")
    elif change == "empty":
        run["inspections"].append([])
    elif change == "search_digest":
        run["searches"][0]["digest"] = "not-a-sha256"
    elif change == "page_digest":
        run["pages"]["P5"]["digest"] = "not-a-sha256"
    else:
        run["inspections"] = [{"P5": True}]
    with pytest.raises(ValueError):
        audit.validate(run)

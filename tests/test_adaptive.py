"""Deterministic storefront and policy checks. No live reads or reference labels in tools."""

import asyncio
import json
from html import escape

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.blind_score import BRIEF, REFERENCE, dashboard, score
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


def test_agent_can_stop_early_and_report_partial_coverage():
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

    result = asyncio.run(
        investigate(
            BRIEF2,
            FunctionModel(model),
            adaptive.Session(BRIEF2, search_reader=fixture, page_reader=read),
        )
    )
    assert result["status"] == "complete" and len(result["calls"]) == 4
    assert result["coverage"]["unresolved"] == ["P1"]
    assert result["coverage"]["supported"] == ["P5"]
    assert result["coverage"]["inspection_fraction"] == 0.5
    assert result["coverage"]["market_recall"] is None


def test_equal_budget_and_regression():
    comparison = dashboard()["adaptive"]
    for arm in ("previous", "current"):
        data = comparison[arm]
        assert (data["requests"], data["reads"], data["cards"]) == (5, 3, 54)
        assert data["precision"] == 1 and data["recall"] == 5 / 6
    assert [row["matches"] for row in comparison["steps"]] == [2, 3, 0]
    assert comparison["coverage"]["inspection_fraction"] == 8 / 9
    assert comparison["coverage"]["withheld"] == 43
    changed = {
        row["name"]: row["after"] for row in comparison["rows"] if row["before"] != row["after"]
    }
    assert changed == {
        "Bret's Garlic & Parsley Butter Crisps, 125g": True,
        "Bret's Mushroom Crisps, 125g": False,
    }
    assert comparison["swaps"] == [
        {"term": "crisps", "hits": 5},
        {"term": "crisps 125g", "hits": 6},
    ]


@pytest.mark.parametrize(
    "change", ["coverage", "cards", "overlap", "route", "candidates", "budget"]
)
def test_detect_unfounded_success(change):
    run = json.loads((REFERENCE.parent / "sous-chef/adaptive.json").read_text())
    assert score(run)["metrics"]["admitted"]["missed"] == ["VE0029"]
    last = run["searches"][-1]
    if change == "coverage":
        run["coverage"]["market_recall"] = 1
    elif change == "cards":
        last["ids"].append("VE0029")
    elif change == "overlap":
        last["overlap"] = 0
    elif change == "route":
        last["query"] = "route-99"
    elif change == "candidates":
        last["candidates"].append("VE0029")
    else:
        run["searches"].append(last)
    with pytest.raises(ValueError):
        score(run)

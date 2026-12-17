import json
from html import escape

import pytest

from evaluations.blind_score import BRIEF, REFERENCE, dashboard, score
from gtm_lab.plugins.ai_visibility.retail import souschef
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, admit, retailer_session

BRIEF2 = Brief.model_validate_json(BRIEF.with_name("blind-crisps.json").read_text())
SKU = "S001"
URL = souschef.SITE + "/products/sea-salt"
TITLE = "Cook's Sea Salt Crisps"
OFFER = {
    "@type": "Offer",
    "sku": SKU,
    "name": TITLE + " - 125g",
    "price": "4.90",
    "priceCurrency": "GBP",
    "availability": "https://schema.org/InStock",
    "url": URL + "?variant=42",
}


def cards(path=URL, sku=SKU, variant=42):
    data = escape(json.dumps({"title": TITLE, "price": "4.90", "variant": variant}))
    return f'<div data-module="product-card" data-sku="{sku}" data-product-data="{data}"><a href="{path}?_pos=1&amp;_sid=tracking"></a></div>'


def search(url):
    assert url == souschef.SITE + "/search?q=potato+crisps"
    return (
        "<title>Search for &quot;potato crisps&quot;</title>"
        + cards()
        + cards("https://example.org/products/bad", "other")
    )


def product(url, change, ingredient):
    assert url == URL
    schema = {
        "@type": "Product",
        "url": URL,
        "name": TITLE,
        "sku": SKU,
        "description": "Real ingredients: smoke.\nIngredients: " + ingredient + ", oil, salt",
        "offers": [
            OFFER
            | {
                "name": TITLE + " - 500g",
                "price": "16.00",
                "sku": "S002",
                "url": URL + "?variant=43",
            },
            OFFER | change,
        ],
    }
    return f'<script type="application/ld+json">{json.dumps(schema)}</script>'


@pytest.mark.parametrize(
    "change,ingredient,accepted",
    [
        ({}, "Potatoes", True),
        ({"priceCurrency": "USD"}, "Potatoes", False),
        ({"price": "4.80"}, "Potatoes", False),
        ({"sku": "S002"}, "Potatoes", False),
        ({"url": URL + "?variant=43"}, "Potatoes", False),
        ({"name": TITLE + " - 500g"}, "Potatoes", False),
        ({"name": TITLE + " - 2 x 125g"}, "Potatoes", False),
        ({"availability": "https://schema.org/OutOfStock"}, "Potatoes", False),
        ({}, "Corn", False),
        ({}, "Sweet potatoes", False),
    ],
)
def test_exact_offer_needs_stock_identity_price_and_ingredients(change, ingredient, accepted):
    s = souschef.Session(search, lambda url: product(url, change, ingredient))
    rows = s.search_products("potato crisps")["results"]
    assert [row["id"] for row in rows] == [SKU]
    assert rows[0]["size"] == "" and "tracking" not in str(rows)
    assert "error" in s.inspect_products(["other"])
    s.inspect_products([SKU])
    assert (admit(BRIEF2, [SKU], s.pages) == {SKU: []}) == accepted


def test_retailer_and_query_isolation():
    assert isinstance(retailer_session(BRIEF2), souschef.Session)
    with pytest.raises(ValueError):
        retailer_session(BRIEF2, {})
    with pytest.raises(ValueError):
        souschef.product_url(URL + "?tracking=1")
    body = search(souschef.search_url("potato crisps"))
    with pytest.raises(ValueError):
        souschef.listings(body, "salt")
    with pytest.raises(ValueError):
        souschef.listings(body + cards(variant=43), "potato crisps")


def record():
    return json.loads((REFERENCE.parent / "sous-chef/live.json").read_text())


def test_frozen_live_study():
    run = record()
    result = score(run)
    assert len(result["rows"]) == 79 and result["eligible"] == 6
    assert result["metrics"]["found"]["total"] == 34
    for stage in ("found", "inspected", "proposed", "admitted"):
        assert result["metrics"][stage]["missed"] == ["VE0022"]
    assert result["metrics"]["admitted"]["precision"] == 1
    assert result["metrics"]["admitted"]["recall"] == 5 / 6
    assert not result["unsupported"] and not result["failed_reads"]
    assert [q["eligible"] for q in dashboard()["second"]["live"]["queries"]] == [4, 0, 1]
    run["pages"]["BD0030"]["offer"] = (
        "https://www.souschef.co.uk/products/crisps-with-black-truffle?variant=40055580262458"
    )
    with pytest.raises(ValueError, match="variant"):
        score(run)


def test_waitrose_fix_is_separate_from_historical_score():
    data = dashboard()
    assert data["totals"]["admitted"] == 3 and data["replay"] == 4
    assert data["checks"] == [40, 40, 40]
    check = json.loads(REFERENCE.with_name("waitrose-check.json").read_text())
    sku = "008974-4285-4286"
    assert all(sku in e["ids"] for e in check["searches"][:2])
    assert (
        check["admission"]
        == admit(Brief.model_validate_json(BRIEF.read_text()), [sku], check["pages"])
        == {sku: []}
    )

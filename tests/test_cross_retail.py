"""Cross-retailer boundaries with a synthetic two-seller item and a failed third source."""

import asyncio
import json
from urllib.parse import urlsplit

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations import cross_retail as study
from gtm_lab.plugins.ai_visibility.retail import agent, shelves
from gtm_lab.plugins.ai_visibility.retail import cross_retail as cr
from gtm_lab.plugins.ai_visibility.validation import digest

BR = cr.PodBrief(
    brand="Grind",
    product="Decaf Eco Pods",
    market="UK",
    pack=10,
    under_pence=600,
    preference="Home compostable when documented",
)
NAME = "Other Decaf Nespresso Original Capsules 10s"
MAXI = "https://www.maxicoffee.com/en-gb/other-p-123.html"
DIRECT = shelves.DIRECT + "/products/123"
IDS = ["maxi:123", "direct:123"]
SEARCH = shelves.ROUTES


def schema(payload):
    return '<script type="application/ld+json">' + json.dumps(payload) + "</script>"


def product(url):
    return {
        "@type": "Product",
        "name": NAME,
        "url": url,
        "brand": {"name": "Other"},
        "gtin13": "8003753168142",
        "sku": "123",
        "@id": "/products/123#product",
        "offers": {
            "@type": "Offer",
            "url": url if url == MAXI else url + "?variant=34",
            "priceCurrency": "GBP",
            "price": "5.99",
            "availability": "https://schema.org/InStock",
        },
    }


def reader(url):
    if url == SEARCH["waitrose"][1]:
        raise TimeoutError("do not expose")
    if url == SEARCH["direct"][1]:
        return (
            '<title>Search: 2 results found for "nespresso decaf"</title>'
            f'<a href="/products/123?_pos=1&amp;_sid=1" aria-label="{NAME}"></a>'
            f'<a href="//evil.invalid/products/123?_pos=2&amp;_sid=2" aria-label="{NAME}"></a>'
        )
    if url == SEARCH["maxi"][1]:
        return f'<a href="{MAXI}"></a>' + schema(
            {
                "@graph": [
                    {"@type": "CollectionPage", "url": url},
                    {"@type": "ItemList", "itemListElement": [{"item": product(MAXI)}]},
                ]
            }
        )
    if url == MAXI:
        return (
            schema({"@graph": [product(url)]})
            + '<button class="add-to-cart" data-pid="123"></button>'
        )
    assert url == DIRECT
    return schema(product(url))


def session():
    s = cr.Session(BR, reader)
    s.discover_retailers(list(SEARCH))
    s.inspect_products(IDS)
    return s


def test_agent_deduplicates_without_borrowing_claims_or_double_charging():
    s = cr.Session(BR, reader)

    def model(messages, info):
        assert "Lavazza" not in str(messages)
        if not s.searches:
            return ModelResponse(
                parts=[ToolCallPart("discover_retailers", {"retailers": list(SEARCH)})]
            )
        if not s.pages:
            assert list(s.hits) == IDS
            return ModelResponse(parts=[ToolCallPart("inspect_products", {"ids": IDS})])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {
                        "selected_ids": [*IDS, "maxi:unknown", IDS[0]],
                        "limitations": "one source failed",
                    },
                )
            ]
        )

    record = asyncio.run(agent.investigate(BR, FunctionModel(model), s))
    assert record["status"] == "complete" and len(record["calls"]) == 3
    assert record["admission"]["maxi:unknown"]
    c = record["coverage"]
    assert (c["unavailable"], c["plausible"], c["verified"], c["groups"]) == (1, 2, 2, 1)
    assert record["confidence"]["corroborated"] == 1
    assert record["confidence"]["minimum_retention"] == 1
    assert "do not expose" not in str(record)
    assert not s.discover_retailers(list(SEARCH))["batches"]
    assert s.inspect_products(IDS)["remaining"] == 10


@pytest.mark.parametrize("change", ["code", "name", "brand", "missing", "held", "unselected"])
def test_one_bad_witness_prevents_corroboration(change):
    s = session()
    p = s.pages[IDS[0]]
    selected = IDS.copy()
    if change == "code":
        p["gtin"] = "08003753168128"
    if change == "name":
        p["name"] = s.searches[1]["cards"][0]["name"] = NAME + " Dark"
    if change == "brand":
        p["brand"] = "Another brand"
    if change == "missing":
        p["gtin"] = ""
    if change == "held":
        p["issues"] = ["Price conflict"]
    if change == "unselected":
        selected.pop()
    report = cr.estimate(BR, list(reversed(s.searches)), s.pages, selected)
    assert cr.confidence(report, s.pages)["corroborated"] == 0
    assert report["groups"] == report["verified"]


@pytest.mark.parametrize(
    "case", ["duplicate", "cross-seller", "url", "missing", "stock", "price", "pack", "machine"]
)
def test_forged_observations_cannot_upgrade_a_sample(case):
    s = session()
    p = s.pages[IDS[0]]
    if case == "duplicate":
        s.searches.append(s.searches[1])
    elif case == "cross-seller":
        s.searches[1]["cards"][0]["url"] = DIRECT
    elif case == "missing":
        s.searches.pop()
    else:
        key, val = {
            "url": ("url", DIRECT),
            "price": ("pence", 600),
            "pack": ("packs", [10, 20]),
            "machine": ("original", False),
            "stock": ("stock", "OutOfStock"),
        }[case]
        p[key] = val
    with pytest.raises(ValueError):
        cr.estimate(BR, s.searches, s.pages, IDS)


@pytest.mark.parametrize(
    "text",
    [
        "10x10",
        "2 × 10",
        "20s",
        "100 Espresso Decaf Capsules",
        "x 30",
        "Grind 10s",
        "Vertuo 10s",
        "Tassimo 10s",
    ],
)
def test_screen_rejects_case_counts_target_and_wrong_machine(text):
    assert not cr.screen(BR, {"name": text + " Decaf Coffee Pods"})


@pytest.mark.parametrize(
    "change",
    [
        "currency",
        "price",
        "stock",
        "incompatible",
        "negated",
        "bundle",
        "pack",
        "target",
        "switch",
        "disabled",
    ],
)
def test_primary_product_constraints_override_merchant_card(change):
    hit = {"id": IDS[0], "name": NAME, "url": MAXI, "price": "£5.99"}
    p = product(MAXI)
    if change == "currency":
        p["offers"]["priceCurrency"] = "EUR"
    if change == "price":
        p["offers"]["price"] = "6.00"
    if change == "stock":
        p["offers"]["availability"] = "https://schema.org/OutOfStock"
    if change == "incompatible":
        p["description"] = "Not compatible with Nespresso Original"
    if change == "negated":
        p["description"] = "Nespresso Original machines are not supported"
    if change == "bundle":
        p["description"] = "Subscription only"
    if change == "pack":
        p["description"] = "Box of 20"
    if change == "target":
        p["brand"]["name"] = "Grind"
    if change == "switch":
        p["sku"] = "321"
    button = '<button class="add-to-cart" data-pid="123"></button>' if change != "disabled" else ""
    html = schema({"@graph": [p]}) + button
    if change == "switch":
        with pytest.raises(ValueError):
            cr.verify(BR, hit, html)
    else:
        assert cr.verify(BR, hit, html)["issues"]


def test_shared_budget_charges_failures_and_rejects_guessed_ids():
    calls = []

    def fail(url):
        calls.append(url)
        if url == SEARCH["direct"][1]:
            return reader(url) + "".join(
                f'<a href="/products/{i}?_pos={i}&amp;_sid=1" aria-label="{NAME}"></a>'
                for i in range(1, 14)
            )
        raise TimeoutError

    s = cr.Session(BR, fail)
    s.discover_retailers(["direct", "direct"])
    assert "error" in s.inspect_products(["maxi:123"])
    assert s.inspect_products(list(s.hits)[:12])["remaining"] == 0
    assert "error" in s.inspect_products(["direct:13"])
    assert len(calls) == 13
    report = cr.estimate(BR, s.searches, s.pages, list(s.pages))
    assert report["verified"] == report["inspected"] == 0
    assert cr.confidence(report, s.pages)["minimum_retention"] is None
    empty = cr.estimate(BR, [], {}, [])
    assert cr.confidence(empty, {})["sample_checked"] is None


def test_study_replays_live_outcomes_and_preserves_control_misses():
    report = study.dashboard()
    # Pin the complete cross-retail.json report reviewed in 1b815ad.
    assert digest(report) == "4ab07aa9a8dc03bf2d55f96c91741afaae1b0752ba1a9296605e2af346234760"
    assert [
        report[k] for k in ("found", "matched", "controls_seen", "controls_admitted", "unlabelled")
    ] == [5, 4, 5, 0, 2]
    assert [s["verified"] for s in report["sources"]] == [1, 5, 0]
    assert report["confidence"]["retained"] == {"maxi": 1, "waitrose": 5, "direct": 6}
    assert report["confidence"]["unread"] == 11
    assert [p["reason"] for p in report["confidence"]["pairs"]] == ["Different barcodes"] * 2
    assert [r["id"] for r in report["offers"] if r["home"]] == ["maxi:90768"]
    run = json.loads((study.DATA / "retail_run.json").read_text())
    run["coverage"]["verified"] += 1
    with pytest.raises(ValueError, match="Coverage mismatch"):
        study.score(run, {})


@pytest.mark.parametrize(
    "claim", ["Industrial compostable", "Home compostable: no", "Not home compostable"]
)
def test_no_preference_uplift_without_positive_home_claim(claim):
    p = product(MAXI)
    p["description"] = claim
    html = schema({"@graph": [p]}) + '<button class="add-to-cart" data-pid="123"></button>'
    row = cr.verify(BR, {"id": IDS[0], "name": NAME, "url": MAXI, "price": "£5.99"}, html)
    assert not row["home"] and not row["issues"]


@pytest.mark.parametrize("shop", ["maxi", "direct"])
@pytest.mark.parametrize(
    "restriction",
    [
        {"eligibleQuantity": {"minValue": 2}},
        {"eligibleRegion": "Ireland"},
        {"ineligibleRegion": ["GB"]},
        {"description": "Ships to Ireland only"},
        {"name": "Monthly subscription only"},
        {"description": "Two boxes of 10 pods"},
        {"name": "20 capsules"},
        {"description": "Nespresso Original is unsupported."},
        {"description": "Does not ship to the UK."},
        {"description": "UK delivery is not available for this offer."},
        {"description": "Does not work with Nespresso Vertuo or with Nespresso Original."},
        {"name": "Not compatible with Nespresso Original"},
        {"description": "No UK delivery."},
        {"description": "Neither pod that requires an adapter works with Nespresso Original."},
        {"description": "Neither blend is at all compatible with Nespresso Original."},
        {
            "description": "Neither blend required for the tasting selection works with Nespresso Original."
        },
        {
            "description": "Not compatible with Vertuo or purpose-built for Nespresso Original machines."
        },
        {"description": "Neither this blend nor the dark roast works with Nespresso Original."},
        {
            "description": "These capsules are not compatible with Vertuo or suitable for Nespresso Original machines."
        },
        {
            "description": "Not compatible with Nespresso Vertuo, nor does it work with Nespresso Original."
        },
        {"description": "Not compatible with Nespresso Vertuo, Tassimo or Nespresso Original."},
        {"description": "Not compatible with Nespresso Vertuo or Nespresso Original."},
        {"shippingDetails": {"shippingDestination": {"addressCountry": "GB"}, "doesNotShip": True}},
    ],
)
def test_restricted_offers_do_not_count_as_verified(shop, restriction):
    url = MAXI if shop == "maxi" else DIRECT

    def restricted(link):
        if link != url:
            return reader(link)
        p = product(link)
        p["offers"].update(restriction)
        if link == MAXI:
            return schema({"@graph": [p]}) + '<button class="add-to-cart" data-pid="123"></button>'
        return schema(p)

    s = cr.Session(BR, restricted)
    s.discover_retailers(list(SEARCH))
    s.inspect_products(IDS)
    row = s.pages[shop + ":123"]
    assert row["gtin"] and row["issues"]
    report = cr.estimate(BR, s.searches, s.pages, IDS)
    assert report["verified"] == 1
    assert cr.confidence(report, s.pages)["corroborated"] == 0


def test_optional_subscription_and_uk_single_pack_remain_eligible():
    p = product(DIRECT)
    p["offers"].update(
        eligibleQuantity={"minValue": 1},
        eligibleRegion=["UK", "Ireland"],
        description="No subscription required.",
    )
    p["description"] = "No subscription required."
    hit = {"id": IDS[1], "name": NAME, "url": DIRECT, "price": ""}
    assert not cr.verify(BR, hit, schema(p))["issues"]


@pytest.mark.parametrize(
    "text",
    [
        "Compatible with Nespresso Original. Not compatible with Nespresso Vertuo.",
        "Nespresso Original compatible, not Vertuo.",
        "No UK delivery fees on this item.",
        "Neither retailer adds a shipping fee to pods that work with Nespresso Original.",
        "Neither retailer sells a pod which works reliably with Nespresso Original.",
        "Neither seller adds a fee for capsules that are fully compatible with Nespresso Original.",
        "Neither retailer charges a delivery fee on pods that work with Nespresso Original.",
        "Neither retailer charges an extra shipping fee on pods that work with Nespresso Original.",
        "Neither retailer charges delivery on pods compatible with Nespresso Original.",
        "Neither retailer charges delivery on a pod that works with Nespresso Original.",
        "Neither a subscription nor a minimum spend is required to order pods compatible with Nespresso Original.",
        "Not for Vertuo - purpose-built for Nespresso Original.",
        "Not for Vertuo, purpose-built for Nespresso Original.",
        "Not for Vertuo — designed for Nespresso Original machines.",
        "(Not for Vertuo) Designed for Nespresso Original machines.",
        "Neither a subscription nor a minimum order is required for Nespresso Original capsules.",
        "No UK shipping charges.",
        "UK delivery excluded from our free shipping promotion. Standard UK shipping is available.",
        "UK delivery is unavailable under our free shipping promotion. Standard UK delivery is available.",
        "Not compatible with Nespresso Vertuo, compatible with Nespresso Original.",
        "Not compatible with Nespresso Vertuo, designed for Nespresso Original machines.",
        "Not compatible with Vertuo, suitable for Nespresso Original.",
        "Not compatible with Vertuo, made for use with Nespresso Original machines.",
        "Not compatible with Nespresso Vertuo but works with Nespresso Original.",
    ],
)
def test_eligible_offer_with_unrelated_exclusions(text):
    p = product(DIRECT)
    p["offers"].update(
        description=text,
        shippingDetails=[
            {"doesNotShip": True, "shippingDestination": {"addressCountry": "IE"}},
            {"doesNotShip": False, "shippingDestination": {"addressCountry": "GB"}},
        ],
    )
    hit = {"id": IDS[1], "name": NAME, "url": DIRECT, "price": ""}
    assert not cr.verify(BR, hit, schema(p))["issues"]


@pytest.mark.parametrize(
    ("description", "eligible"),
    [
        ("Neither pod that the retailer charges extra for works with Nespresso Original.", False),
        (
            "Neither capsule the retailer charges a delivery fee for is compatible with Nespresso Original.",
            False,
        ),
        (
            "Neither pod for which the retailer adds a surcharge works with Nespresso Original.",
            False,
        ),
        ("Neither pod that the retailer sells separately works with Nespresso Original.", False),
        ("Neither retailer charges extra for either pod that works with Nespresso Original.", True),
        ("Neither discount applies to pods that reliably work with Nespresso Original.", True),
        ("Neither voucher covers capsules which are designed for Nespresso Original.", True),
        ("Neither voucher covers pods which are tested and work with Nespresso Original.", True),
        (
            "Neither offer includes a discount on pods that consistently work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer offers free delivery on pods that consistently work with Nespresso Original.",
            True,
        ),
        ("Neither discount applies to pods that work with Nespresso Original.", True),
        (
            "Neither retailer pays the shipping fee for pods that work with Nespresso Original.",
            True,
        ),
        ("Neither of the two discount packs works with Nespresso Original.", False),
        ("Neither discount pack is compatible with Nespresso Original.", False),
        ("Neither of the coupon packs works with Nespresso Original.", False),
        ("Neither of the two packs works with Nespresso Original.", False),
        ("Neither discount applies to packs that work with Nespresso Original.", True),
        ("Neither capsule discount applies to pods that work with Nespresso Original.", True),
        ("Neither product voucher covers pods that work with Nespresso Original.", True),
        (
            "Neither retailer offers a discount on decaf nor regular capsules that work with Nespresso Original.",
            True,
        ),
        (
            "Neither seller waives postage on pods nor capsules that work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer offers free shipping on pods, nor on capsules that work with Nespresso Original.",
            True,
        ),
        ("Neither retailer offers free shipping on pods that work with Nespresso Original.", True),
        (
            "Neither pod the retailer sells to shoppers who own an adapter works with Nespresso Original.",
            False,
        ),
        (
            "Neither capsule the retailer charges extra for in regions that require an adapter fits Nespresso Original.",
            False,
        ),
        (
            "Neither capsule the shop sells as a product designed to reduce waste works with Nespresso Original.",
            False,
        ),
        (
            "Neither capsule the shop sells as a compostable product works with Nespresso Original.",
            False,
        ),
        ("Neither shop offers free delivery on pods proven to work with Nespresso Original.", True),
        (
            "Neither seller charges extra for capsules certified to work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer offers free delivery for pods tested in a lab to work with Nespresso Original.",
            True,
        ),
        ("Neither seller charges extra for capsules tested to work with Nespresso Original.", True),
        (
            "Neither seller charges extra for capsules that are certified to work with Nespresso Original.",
            True,
        ),
        (
            "Neither Waitrose nor Ocado charges a delivery fee on pods that work with Nespresso Original.",
            True,
        ),
        ("Neither company charges delivery on pods that work with Nespresso Original.", True),
        (
            "Neither retailer’s website charges a fee for pods that work with Nespresso Original.",
            True,
        ),
        ("Neither pod sold by Waitrose or Ocado works with Nespresso Original.", False),
        (
            "Neither SKU that the retailer sells to subscribers works with Nespresso Original.",
            False,
        ),
        (
            "Neither sample that the retailer sells to subscribers works with Nespresso Original.",
            False,
        ),
        (
            "Neither of the ones the retailer sells to subscribers works with Nespresso Original.",
            False,
        ),
        (
            "Neither capsule that the retailer sells to subscribers works with Nespresso Original.",
            False,
        ),
        ("Neither retailer charges a fee when a pod works with Nespresso Original.", True),
        ("Neither retailer adds a fee if a capsule works with Nespresso Original.", True),
        ("Neither retailer charges a fee for a pod that works with Nespresso Original.", True),
        (
            "Neither retailer that sells these pods adds a delivery fee on pods that work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer that offers subscriptions charges delivery on pods that work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer serving the UK charges shipping on pods that work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer outside the UK adds a fee for pods that work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer in the UK charges shipping on pods that work with Nespresso Original.",
            True,
        ),
        (
            "Neither capsule our shop offers when stock is available works with Nespresso Original.",
            False,
        ),
        ("Neither pod our retailer sells if ordered online works with Nespresso Original.", False),
        (
            "Neither capsule that our shop offers when stock is available works with Nespresso Original.",
            False,
        ),
        (
            "Neither capsule the shop offers when stock is available works with Nespresso Original.",
            False,
        ),
        (
            "Neither retailer charges shipping for pods that customers say work with Nespresso Original.",
            True,
        ),
        (
            "Neither seller adds a delivery fee to capsules that our engineers guarantee will work with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer charges shipping for pods that we guarantee will work with Nespresso Original.",
            True,
        ),
        (
            "Neither capsule the retailer sells if you order online works with Nespresso Original.",
            False,
        ),
        (
            "Neither capsule the retailer includes when you order online works with Nespresso Original.",
            False,
        ),
        (
            "Neither capsule the retailer sells if ordered online works with Nespresso Original.",
            False,
        ),
        ("Neither retailer charges if a capsule works with Nespresso Original.", True),
        (
            "Neither pod the shop sells online when stock is available works with Nespresso Original.",
            False,
        ),
        (
            "Neither pod our shop sells to subscribers if ordered online works with Nespresso Original.",
            False,
        ),
        (
            "Neither capsule our retailer sells online if you order early works with Nespresso Original.",
            False,
        ),
        ("Neither retailer charges delivery on pods that can work with Nespresso Original.", True),
        (
            "Neither retailer charges shipping on pods which have been tested to work with Nespresso Original.",
            True,
        ),
        ("Neither retailer charges for pods designed to work with Nespresso Original.", True),
        (
            "Neither retailer charges a fee on pods which we know work with Nespresso Original.",
            True,
        ),
        (
            "Neither pod that fits the Nespresso Original capsule holder works with Nespresso Original machines.",
            False,
        ),
        (
            "Neither capsule that fits the Nespresso Original display rack is compatible with Nespresso Original machines.",
            False,
        ),
        (
            "Neither pod that works with Nespresso Original in a reusable adapter fits Nespresso Original machines on its own.",
            False,
        ),
        ("Neither pod that requires an adapter works with Nespresso Original.", False),
        ("Neither blend that ships in the trial pack works with Nespresso Original.", False),
        ("Neither blend is at all compatible with Nespresso Original.", False),
        ("Neither retailer adds a shipping fee to pods that work with Nespresso Original.", True),
        (
            "Neither seller adds a fee for capsules that are fully compatible with Nespresso Original.",
            True,
        ),
        (
            "Neither retailer charges a delivery fee on pods that work with Nespresso Original.",
            True,
        ),
        ("Neither retailer charges shipping on pods compatible with Nespresso Original.", True),
        ("Neither retailer adds a fee for pods that work reliably with Nespresso Original.", True),
        ("Neither pod in the trial pack is suitable for Nespresso Original.", False),
        ("Not for Vertuo — designed for Nespresso Original machines.", True),
        ("Not compatible with Vertuo or purpose-built for Nespresso Original machines.", False),
    ],
)
def test_bound_compatibility_claims_across_sellers_and_alternatives(description, eligible):
    check_purchase({}, {"description": description}, eligible)


PAID_TIER = {"@type": "MemberProgramTier", "name": "Paid subscription"}


def unit_price(**changes):
    return {"@type": "UnitPriceSpecification", "price": "5.99", "priceCurrency": "GBP", **changes}


@pytest.mark.parametrize(
    "item_fields,terms,eligible",
    [
        ({}, {"description": "£5.99/month. Buy without subscribing for £7.50."}, False),
        ({}, {"description": "£5.99 per month."}, False),
        ({}, {"description": "£5.99 every 4 weeks."}, False),
        ({}, {"description": "£4.50/month. Buy without subscribing for £5.99."}, True),
        ({}, {"description": "Minimum order £20 with free delivery."}, False),
        ({}, {"description": "Min. order £20."}, False),
        ({}, {"description": "No £20 minimum order."}, True),
        ({}, {"description": "No minimum order of £20."}, True),
        ({}, {"description": "Free delivery with a £20 minimum spend."}, True),
        ({}, {"description": "£20 minimum spend required for free shipping."}, True),
        ({}, {"priceSpecification": unit_price(validThrough="2020-01-01")}, False),
        ({}, {"priceSpecification": [unit_price(validFrom="2099-01-01")]}, False),
        (
            {},
            {
                "priceSpecification": [
                    unit_price(price="7.99", validThrough="2020-01-01"),
                    unit_price(),
                ]
            },
            True,
        ),
        ({}, {"description": "Twin pack, 10 capsules per sleeve."}, False),
        ({"description": "Twin pack, 10 capsules per sleeve."}, {}, False),
        ({}, {"description": "Contains regular caffeinated coffee."}, False),
        ({}, {"description": "Not caffeinated."}, True),
        ({}, {"description": "A decaf alternative to caffeinated coffee."}, True),
        ({}, {"description": "Subscription £4.99 / One-off £5.99"}, True),
        ({}, {"description": "One-off £5.99 / Subscription £4.99"}, True),
        ({"description": "Caffeinated coffee."}, {}, False),
        ({}, {"description": "Caffeinated capsules."}, False),
        ({}, {"description": "Does not contain caffeinated coffee."}, True),
        ({}, {"description": "Not made with caffeinated coffee."}, True),
        ({}, {"description": "Doesn’t use regular caffeinated coffee."}, True),
        ({}, {"description": "Contains caffeinated coffee."}, False),
        ({}, {"description": "Order minimum £20."}, False),
        ({}, {"description": "Minimum basket subtotal £20."}, False),
        ({}, {"description": "£20 basket minimum."}, False),
        ({}, {"description": "Bundle: 2 × 10s."}, False),
        ({}, {"description": "2x10s"}, False),
        ({}, {"description": "10s x 2"}, False),
        ({}, {"description": "1 x 10s"}, True),
        (
            {},
            {
                "priceSpecification": [
                    unit_price(),
                    unit_price(
                        priceType="https://schema.org/StrikethroughPrice", validThrough="2020-01-01"
                    ),
                ]
            },
            True,
        ),
        (
            {},
            {
                "priceSpecification": [
                    unit_price(validForMemberTier=PAID_TIER),
                    unit_price(price=7.5),
                ]
            },
            False,
        ),
        (
            {},
            {"priceSpecification": [unit_price(validForMemberTier=PAID_TIER), unit_price()]},
            True,
        ),
        (
            {},
            {
                "priceSpecification": [
                    unit_price(validForMemberTier=PAID_TIER, validThrough="2020-01-01"),
                    unit_price(),
                ]
            },
            True,
        ),
        (
            {},
            {
                "priceSpecification": [
                    unit_price(validForMemberTier=PAID_TIER),
                    unit_price(validThrough="2020-01-01"),
                ]
            },
            False,
        ),
        ({}, {"validForMemberTier": {"@id": "#club"}}, False),
        (
            {},
            {
                "priceSpecification": [
                    unit_price(),
                    unit_price(
                        priceType={"@id": "https://schema.org/StrikethroughPrice"},
                        validThrough="2020-01-01",
                    ),
                ]
            },
            True,
        ),
        ({}, {"description": "Our family has roasted coffee since the 1990s."}, True),
        (
            {},
            {
                "description": "Our family has roasted coffee since the 1990s. One sleeve of 10 capsules."
            },
            True,
        ),
        ({"description": "Our family has roasted coffee since the 1990s."}, {}, True),
        ({}, {"description": "£5.99 with subscription. One-off price £7.50."}, False),
        ({}, {"description": "Subscription price £5.99."}, False),
        ({}, {"description": "One-off price £5.99. Subscription price £4.99."}, True),
        ({}, {"description": "£4.99 with subscription. £5.99 buy once."}, True),
        ({}, {"description": "Minimum order £20."}, False),
        ({}, {"description": "£20 minimum spend, free shipping on all orders."}, False),
        ({}, {"description": "£5.99 on a monthly subscription."}, False),
        ({}, {"description": "Minimum order value of £5.99."}, True),
        ({}, {"description": "Minimum spend £20 for free delivery."}, True),
        ({}, {"eligibleTransactionVolume": {"priceCurrency": "GBP", "minPrice": 20}}, False),
        ({}, {"eligibleTransactionVolume": {"priceCurrency": "GBP", "minPrice": "5.99"}}, True),
        ({}, {"eligibleTransactionVolume": {"priceCurrency": "GBP", "maxPrice": 5}}, False),
        ({}, {"priceValidUntil": "2020-01-01"}, False),
        ({}, {"validThrough": "2020-01-01T00:00:00Z"}, False),
        ({}, {"validFrom": "2099-01-01T00:00:00Z"}, False),
        ({}, {"validFrom": "2020-01-01", "priceValidUntil": "2099-01-01"}, True),
        ({}, {"priceValidUntil": "invalid"}, False),
        ({"description": "Two sleeves of 10 capsules."}, {}, False),
        ({}, {"description": "Two sleeves of 10 capsules."}, False),
        ({}, {"description": "One sleeve of 10 capsules."}, True),
        ({}, {"description": "Non-decaf capsules."}, False),
    ],
)
def test_bound_purchase_terms(item_fields, terms, eligible):
    check_purchase(item_fields, terms, eligible)


@pytest.mark.parametrize(
    "field, record, eligible",
    [
        ("priceSpecification", unit_price(validForMemberTier=PAID_TIER), False),
        ("priceSpecification", unit_price(validThrough="2020-01-01"), False),
        ("priceSpecification", unit_price(), True),
        ("priceSpecification", None, False),
        (
            "shippingDetails",
            {"doesNotShip": True, "shippingDestination": {"addressCountry": "GB"}},
            False,
        ),
        (
            "shippingDetails",
            {"doesNotShip": True, "shippingDestination": {"addressCountry": "IE"}},
            True,
        ),
        ("shippingDetails", None, False),
        ("eligibleQuantity", {"minValue": 2}, False),
        ("eligibleTransactionVolume", {"minPrice": 20}, False),
    ],
)
def test_page_local_offer_terms(field, record, eligible):
    records = [{"@id": "#term", **record}] if record else []
    check_purchase({}, {field: {"@id": "#term"}}, eligible, records)


@pytest.mark.parametrize(
    "rate,eligible",
    [
        (unit_price(referenceQuantity={"value": 100, "unitCode": "GRM"}), False),
        (unit_price(referenceQuantity={"value": 1, "unitCode": "KGM"}), False),
        (unit_price(unitCode="MON", billingDuration="P1M"), False),
        (unit_price(unitText="per month"), False),
        (unit_price(billingIncrement=1), False),
        (unit_price(eligibleQuantity={"minValue": 2}), False),
        (unit_price(eligibleQuantity={"minValue": 1}), True),
        (unit_price(eligibleTransactionVolume={"minPrice": 20}), False),
        (unit_price(eligibleTransactionVolume={"minPrice": 5}), True),
        (unit_price(eligibleRegion="IE"), False),
        (unit_price(unitCode="C62"), True),
        (unit_price(referenceQuantity={"value": 1, "unitText": "pack"}), True),
    ],
)
def test_public_price_must_buy_a_single_pack(rate, eligible):
    check_purchase(
        {},
        {
            "priceSpecification": [
                unit_price(validForMemberTier=PAID_TIER),
                rate,
                unit_price(price=7.50),
            ]
        },
        eligible,
    )


def test_conflicting_page_references_cannot_supply_a_public_price():
    records = [
        dict(unit_price(), **{"@id": "#price"}),
        dict(unit_price(price=7.5), **{"@id": "#price"}),
    ]
    check_purchase({}, {"priceSpecification": {"@id": "#price"}}, False, records)


def test_linked_destination_on_linked_shipping_terms():
    records = [
        {"@id": "#terms", "shippingDestination": {"@id": "#uk"}, "doesNotShip": True},
        {"@id": "#uk", "addressCountry": "GB"},
    ]
    check_purchase({}, {"shippingDetails": {"@id": "#terms"}}, False, records)


@pytest.mark.parametrize(
    "terms,eligible",
    [
        ({}, True),
        ({"priceSpecification": unit_price(eligibleQuantity={"@id": "#minimum"})}, False),
        ({"shippingDetails": {"doesNotShip": True, "shippingDestination": "GB"}}, False),
        (
            {"priceSpecification": [unit_price(eligibleQuantity={"minValue": 2}), unit_price()]},
            True,
        ),
    ],
)
def test_linked_offer_and_minimum(terms, eligible):
    check_purchase({}, terms, eligible, [{"@id": "#minimum", "minValue": 2}], linked=True)


def check_purchase(item_fields, terms, eligible, records=(), *, linked=False):
    from gtm_lab.plugins.ai_visibility.retail import source_discovery as src

    def nodes(p):
        if not linked:
            return [p, *records]
        offer = p["offers"]
        p["offers"] = {"@id": "#purchase"}
        return [p, {"@id": "#purchase", **offer}, *records]

    def read(url):
        if url not in (MAXI, DIRECT):
            return reader(url)
        p = product(url)
        p.update(item_fields)
        p["offers"].update(terms)
        if url == MAXI:
            return (
                schema({"@graph": nodes(p)})
                + '<button class="add-to-cart" data-pid="123"></button>'
            )
        return "".join(map(schema, nodes(p)))

    s = cr.Session(BR, read)
    s.discover_retailers(list(SEARCH))
    s.inspect_products(IDS)
    report = cr.estimate(BR, s.searches, s.pages, IDS)
    assert report["verified"] == (2 if eligible else 0)
    code = s.pages[IDS[0]]["gtin"]
    targets = {code: {"brand": "Other"}}
    url = "https://alternative.co.uk/products/other-decaf"
    item = product(url)
    item.update(item_fields)
    item["offers"].update(url=url, **terms)
    alt = src.inspect(url, targets, lambda _: schema({"@graph": nodes(item)}))
    result = src.report([alt], targets)
    assert result["matched"] == [code]
    assert result["alternatives"] == ([code] if eligible else [])


@pytest.mark.parametrize("shop,url", [(IDS[0], MAXI), (IDS[1], DIRECT)])
def test_linked_offer_must_still_match_the_listing(shop, url):
    p = product(url)
    offer = p["offers"]
    offer.update({"@id": "#purchase", "url": url + "?variant=wrong"})
    p["offers"] = {"@id": "#purchase"}
    hit = {"name": NAME, "id": shop, "url": url, "price": "£5.99"}
    with pytest.raises(ValueError, match="Wrong SKU|Wrong variant"):
        cr.verify(BR, hit, schema({"@graph": [p, offer]}))


@pytest.mark.parametrize("shop,url", [(IDS[0], MAXI), (IDS[1], DIRECT)])
def test_non_decaf_card_and_product_cannot_verify(shop, url):
    name = NAME.replace("Decaf", "Non-Decaf")
    hit = {"name": name, "id": shop, "url": url, "price": "£5.99"}
    row = cr.verify(BR, hit, reader(url).replace(NAME, name))
    assert row["gtin"] and "Check decaf coffee pods" in row["issues"]


def test_validity_uses_uk_days_and_offset_timestamps():
    from datetime import datetime

    from gtm_lab.plugins.ai_visibility.retail.offer_terms import current_offer

    now = datetime.fromisoformat("2026-07-14T23:30:00Z")
    assert current_offer({"validFrom": "2026-07-15", "priceValidUntil": "2026-07-15"}, now)
    assert not current_offer({"priceValidUntil": "2026-07-14"}, now)
    assert current_offer({"validThrough": "2026-07-15T00:30:00+01:00"}, now)
    assert not current_offer({"availabilityStarts": "2026-07-15T00:31:00"}, now)
    assert not current_offer({"availabilityEnds": "2026-07-14T23:29:59Z"}, now)


@pytest.mark.parametrize("shop,url", [(IDS[0], MAXI), (IDS[1], DIRECT)])
@pytest.mark.parametrize("graph", [True, False])
def test_bind_target_before_checking_product_uniqueness(shop, url, graph):
    hit = {"name": NAME, "id": shop, "url": url, "price": "£5.99"}
    other = product(url + "-recommended")
    other.update({"@id": "#recommended", "sku": "456", "name": "Different brand"})
    other["offers"]["price"] = "12.00"

    def page():
        return reader(url) + schema({"@graph": [other]} if graph else other)

    row = cr.verify(BR, hit, page())
    assert row["issues"] == [] and row["pence"] == 599
    path = urlsplit(url).path
    for alias in (url, path, path.split("/")[-1], path + "#product", path + "?utm_source=related"):
        other["url"] = alias
        with pytest.raises(ValueError):
            cr.verify(BR, hit, page())
    other.pop("url")
    other["@id"] = path + "#product"
    with pytest.raises(ValueError):
        cr.verify(BR, hit, page())


@pytest.mark.parametrize("shop,url", [(IDS[0], MAXI), (IDS[1], DIRECT)])
def test_relative_product_url_retains_seller_offer_binding(shop, url):
    p = product(url)
    p["url"] = urlsplit(url).path
    hit = {"name": NAME, "id": shop, "url": url, "price": "£5.99"}
    html = schema(p) + '<button class="add-to-cart" data-pid="123"></button>'
    assert cr.verify(BR, hit, html)["issues"] == []


@pytest.mark.parametrize("shop,url", [(IDS[0], MAXI), (IDS[1], DIRECT)])
@pytest.mark.parametrize("linked", [True, False])
@pytest.mark.parametrize("has_url", [False, True])
def test_recommendation_uses_offer_url(shop, url, linked, has_url):
    hit = {"name": NAME, "id": shop, "url": url, "price": "£5.99"}
    other = product(url + "-recommended")
    if not has_url:
        other.pop("url")
    other.update({"@id": "#recommendation", "sku": "456"})
    offer = other["offers"]
    nodes = [other]
    if linked:
        offer["@id"] = "#other-offer"
        other["offers"] = {"@id": "#other-offer"}
        nodes.append(offer)

    def page():
        return reader(url) + schema({"@graph": nodes})

    assert not cr.verify(BR, hit, page())["issues"]
    offer["price"] = "7.50"
    offer["url"] = product(url)["offers"]["url"]
    with pytest.raises(ValueError):
        cr.verify(BR, hit, page())


@pytest.mark.parametrize(
    "alias", ["?variant=34", DIRECT + "?variant=34", "/products/123/?variant=34&utm_source=related"]
)
def test_selected_variant_participates_in_uniqueness(alias):
    hit = {"name": NAME, "id": IDS[1], "url": DIRECT, "price": "£5.99"}
    other = product(DIRECT)
    other["url"] = alias
    other["offers"]["price"] = "7.50"
    with pytest.raises(ValueError):
        cr.verify(BR, hit, reader(DIRECT) + schema(other))
    other["url"] = alias.replace("34", "55")
    other["offers"]["url"] = DIRECT + "?variant=55"
    assert not cr.verify(BR, hit, reader(DIRECT) + schema(other))["issues"]


@pytest.mark.parametrize("shop,url", [(IDS[0], MAXI), (IDS[1], DIRECT)])
@pytest.mark.parametrize("identity", ["relative", "absolute", "fragment"])
def test_product_id_can_bind_the_listing(shop, url, identity):
    hit = {"name": NAME, "id": shop, "url": url, "price": "£5.99"}
    p = product(url)
    del p["url"]

    def page():
        return schema(p) + '<button class="add-to-cart" data-pid="123"></button>'

    p["@id"] = {"relative": urlsplit(url).path, "absolute": url, "fragment": ""}[
        identity
    ] + "#product"
    assert not cr.verify(BR, hit, page())["issues"]
    p["@id"] = url + "-other#product"
    with pytest.raises(ValueError):
        cr.verify(BR, hit, page())

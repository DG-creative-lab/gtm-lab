import json
import socket
from io import StringIO

import pytest

from evaluations import source_discovery as study
from gtm_lab.adapters import google_answers
from gtm_lab.plugins.ai_visibility.retail import public_product as pp
from gtm_lab.plugins.ai_visibility.retail import source_discovery as src
from gtm_lab.plugins.ai_visibility.validation import digest

URL = "https://alternative.co.uk/products/decaf-10"
CODE = "08002200141820"
TARGETS = {CODE: {"brand": "Kimbo"}}


def product():
    return {
        "@type": "Product",
        "name": "Kimbo decaf 10 capsules",
        "description": "Nespresso Original compatible",
        "gtin13": CODE[1:],
        "brand": {"name": "Kimbo"},
        "url": URL,
        "offers": {
            "@type": "Offer",
            "url": URL,
            "priceCurrency": "GBP",
            "price": "5.99",
            "availability": "https://schema.org/InStock",
        },
    }


def page(*items):
    return '<script type="application/ld+json">' + json.dumps({"@graph": items}) + "</script>"


def test_positive_distinct_barcodes():
    row = src.inspect(URL, TARGETS, lambda _: page(product()))
    assert row["issues"] == []
    assert row["pence"] == 599 and row["gtin"] == CODE
    assert src.report([row, row], TARGETS)["alternatives"] == [CODE]


@pytest.mark.parametrize(
    "scope,key,value",
    [
        ("offer", "price", 6),
        ("offer", "price", -1),
        ("offer", "priceCurrency", "EUR"),
        ("offer", "availability", "https://schema.org/OutOfStock"),
        ("offer", "url", URL + "?variant=2"),
        ("product", "gtin13", "8002200141822"),
        ("product", "gtin14", "08003753168142"),
        ("product", "name", "10 regular capsules"),
        ("product", "name", "Decaf 10 x 10 capsules"),
        ("product", "name", "Decaf 10 x 53 g pods"),
        ("product", "name", "Decaf subscription 10 capsules"),
        ("product", "description", "Not for Nespresso Original"),
        ("product", "description", "Nespresso Original and Vertuo"),
        ("product", "brand", "Kimbo Copy"),
        ("product", "url", URL + "/wrong"),
        ("product", "offers", []),
    ],
)
def test_ambiguous_or_different_offer(scope, key, value):
    p = product()
    (p["offers"] if scope == "offer" else p)[key] = value
    assert pp.facts(URL, page(p), TARGETS)["issues"]


@pytest.mark.parametrize(
    ("scope", "key", "value", "issue"),
    [
        ("product", "name", "Kimbo decaf capsules, 2 boxes of 10", "Check single ten-pack"),
        ("product", "name", "Kimbo decaf capsules, two 10-pod boxes", "Check single ten-pack"),
        ("offer", "eligibleQuantity", {"minValue": 2}, "Check one-box offer quantity"),
        ("offer", "description", "Monthly subscription only", "Subscription-only offer"),
        ("offer", "eligibleRegion", {"@type": "Country", "name": "Ireland"}, "Check UK market"),
        ("offer", "ineligibleRegion", ["GB"], "Check UK market"),
        (
            "offer",
            "shippingDetails",
            {"shippingDestination": {"addressCountry": "GB"}, "doesNotShip": True},
            "Check UK market",
        ),
        (
            "offer",
            "shippingDetails",
            [
                {"doesNotShip": False},
                {
                    "shippingDestination": [{"addressCountry": "GB"}, {"addressCountry": "IE"}],
                    "doesNotShip": "true",
                },
            ],
            "Check UK market",
        ),
        ("offer", "description", "Ships to Ireland only", "Check UK market"),
        ("offer", "description", "Does not ship to the UK.", "Check UK market"),
        ("offer", "description", "UK delivery is not available for this offer.", "Check UK market"),
        ("offer", "description", "UK delivery is unavailable for this deal.", "Check UK market"),
        ("offer", "description", "We don’t deliver to Great Britain.", "Check UK market"),
        ("offer", "description", "UK shipping is unavailable.", "Check UK market"),
        ("offer", "description", "No delivery to the United Kingdom.", "Check UK market"),
        ("offer", "description", "Delivery to the UK is not available.", "Check UK market"),
    ],
)
def test_conflicting_offer_remains_matched_but_cannot_rescue_the_product(scope, key, value, issue):
    p = product()
    (p["offers"] if scope == "offer" else p)[key] = value
    row = src.inspect(URL, TARGETS, lambda _: page(p))
    assert row["gtin"] == CODE and row["pence"] == 599
    assert issue in row["issues"]
    report = src.report([row], TARGETS)
    assert report["matched"] == [CODE] and report["alternatives"] == []
    assert src.review_queue([row], TARGETS)[0]["checks"] == row["issues"]


@pytest.mark.parametrize(
    ("name", "description", "conflicts"),
    [
        ("Kimbo non-decaf 10 capsules", "Nespresso Original compatible.", True),
        (
            "Kimbo Decaf 10 capsules",
            "Nespresso Original compatible. Contains regular caffeinated coffee.",
            True,
        ),
        ("Kimbo Decaf 10 capsules", "Nespresso Original compatible. Not decaf.", True),
        ("Kimbo Decaf 10 capsules", "Nespresso Original compatible; not caffeinated.", False),
        (
            "Kimbo Decaf 10 capsules",
            "Nespresso Original compatible. A decaf alternative to caffeinated coffee.",
            False,
        ),
    ],
)
def test_product_caffeine_claims_preserve_identity_and_review_conflicts(
    name, description, conflicts
):
    item = product()
    item.update(name=name, description=description)
    row = src.inspect(URL, TARGETS, lambda _: page(item))
    assert row["gtin"] == CODE and row["pence"] == 599
    assert row["original"]
    report = src.report([row], TARGETS)
    assert report["matched"] == [CODE]
    if conflicts:
        assert "Check decaf pod identity" in row["issues"]
        assert report["alternatives"] == []
        assert src.review_queue([row], TARGETS)[0]["checks"] == row["issues"]
    else:
        assert row["issues"] == [] and report["alternatives"] == [CODE]


def test_a_single_box_can_qualify_with_explicit_british_availability():
    p = product()
    p["name"] = "Kimbo decaf capsules, one box of 10"
    p["offers"].update(
        eligibleQuantity={"minValue": 1, "maxValue": 3},
        eligibleRegion=[{"@type": "Country", "name": "GB"}, "Ireland"],
        ineligibleRegion=["France"],
        description="Ships to the UK and Ireland only. No subscription required.",
    )
    row = src.inspect(URL, TARGETS, lambda _: page(p))
    assert row["issues"] == []
    assert src.report([row], TARGETS)["alternatives"] == [CODE]


def test_page_mentions_never_supply_offer_facts():
    p = product()
    p["description"] = ""
    row = pp.facts(URL, page(p) + "Nespresso Original and home compostable", TARGETS)
    assert row["mentions"] == ["Original", "Home composting"]
    assert not row["original"] and row["issues"]
    assert not pp.facts(URL, page(p, p), TARGETS)["gtin"]
    assert pp.brand_hint("https://www.kimbo.co.uk/products/decaf", TARGETS) == "Kimbo"
    assert not pp.brand_hint("https://kimbo.unrelated.co.uk/products/decaf", TARGETS)


def test_microdata_scope_and_out_of_stock():
    html = f"""
    <meta itemprop="gtin13" content="8003753168142">
    <div itemscope itemtype="https://schema.org/Product">
    <meta itemprop="name" content="Decaf Nespresso Original capsules 10 pcs">
    <meta itemprop="url" content="{URL}">
    <meta itemprop="gtin13" content="{CODE[1:]}">
    <span itemprop="brand" itemscope itemtype="https://schema.org/Brand"><meta itemprop="name" content="Kimbo"></span>
    <span itemprop="offers" itemscope itemtype="https://schema.org/Offer">
    <meta itemprop="url" content="{URL}"><meta itemprop="price" content="2.87">
    <meta itemprop="priceCurrency" content="GBP">
    <link itemprop="availability" href="https://schema.org/OutOfStock"></span></div>
    <span data-micro-availability="https://schema.org/InStock">In stock</span>"""
    row = pp.facts(URL, html, TARGETS)
    assert row["packs"] == [10] and row["gtin"] == CODE and row["pence"] == 287
    assert row["issues"] == ["Offer marked out of stock"]
    assert not pp.facts(URL, html * 2, TARGETS)["gtin"]
    assert pp.facts(URL, html + page(product()), TARGETS)["issues"]

    restrictions = """
      <span itemprop="eligibleQuantity" itemscope itemtype="https://schema.org/QuantitativeValue">
        <meta itemprop="minValue" content="2">
      </span>
      <span itemprop="eligibleRegion" itemscope itemtype="https://schema.org/Country">
        <meta itemprop="name" content="IE">
      </span>
      <meta itemprop="description" content="Monthly subscription only">
    """
    changed = html.replace("</span></div>", restrictions + "</span></div>").replace(
        "OutOfStock", "InStock"
    )
    held = pp.facts(URL, changed, TARGETS)
    assert held["gtin"] == CODE
    assert held["issues"] == [
        "Check one-box offer quantity",
        "Subscription-only offer",
        "Check UK market",
    ]

    for term in [
        (
            '<span itemprop="priceSpecification" itemscope itemtype="https://schema.org/UnitPriceSpecification">'
            '<meta itemprop="price" content="2.87"><meta itemprop="validThrough" content="2020-01-01"></span>'
        ),
        (
            '<span itemprop="priceSpecification" itemscope itemtype="https://schema.org/UnitPriceSpecification">'
            '<meta itemprop="price" content="2.87"><link itemprop="validForMemberTier" href="#club"></span>'
        ),
        (
            '<span itemprop="priceSpecification" itemscope itemtype="https://schema.org/UnitPriceSpecification">'
            '<meta itemprop="price" content="2.87"><span itemprop="referenceQuantity" itemscope '
            'itemtype="https://schema.org/QuantitativeValue"><meta itemprop="value" content="100">'
            '<meta itemprop="unitCode" content="GRM"></span></span>'
        ),
        (
            '<span itemprop="priceSpecification" itemscope itemtype="https://schema.org/UnitPriceSpecification">'
            '<meta itemprop="price" content="2.87"><span itemprop="eligibleQuantity" itemscope '
            'itemtype="https://schema.org/QuantitativeValue"><meta itemprop="minValue" content="2"></span></span>'
        ),
        '<time itemprop="validFrom" datetime="2099-01-01">Later</time>',
        '<meta itemprop="priceValidUntil" content="2020-01-01">',
        (
            '<span itemprop="eligibleTransactionVolume" itemscope itemtype="https://schema.org/PriceSpecification">'
            '<meta itemprop="priceCurrency" content="GBP"><data itemprop="minPrice" value="20">£20</data></span>'
        ),
    ]:
        limited = html.replace("</span></div>", term + "</span></div>").replace(
            "OutOfStock", "InStock"
        )
        result = pp.facts(URL, limited, TARGETS)
        assert result["gtin"] == CODE and result["issues"]

    shipping = """
    <span itemprop="shippingDetails" itemscope itemtype="https://schema.org/OfferShippingDetails">
        <meta itemprop="doesNotShip" content="true">
        <span itemprop="shippingDestination" itemscope itemtype="https://schema.org/DefinedRegion">
            <meta itemprop="addressCountry" content="GB">
        </span>
    </span>
    """
    blocked = html.replace("</span></div>", shipping + "</span></div>").replace(
        "OutOfStock", "InStock"
    )
    for tag, expected in [
        ('<meta itemprop="doesNotShip" content="true">', True),
        ('<span itemprop="doesNotShip">true</span>', True),
        (
            '<table><tr><td><template><td itemprop="doesNotShip">true</td></template></td></tr></table>',
            False,
        ),
        ('<ul><li><template><li itemprop="doesNotShip">true</li></template></li></ul>', False),
        (
            '<ul><li><template><li itemprop="doesNotShip">false</li></template><span itemprop="doesNotShip">true</span></li></ul>',
            True,
        ),
        (
            '<dl><dt>Shipping excluded<dd itemprop="doesNotShip">false<dt>Carrier<dd>Royal Mail</dl>',
            False,
        ),
        (
            '<dl><dt>Shipping excluded<dd itemprop="doesNotShip">true<dt>Carrier<dd>Royal Mail</dl>',
            True,
        ),
        ('<table><tr><td itemprop="doesNotShip">false<td>Carrier</table>', False),
        ('<p itemprop="doesNotShip">false<p>Carrier', False),
        ('<ul><li itemprop="doesNotShip">true</ul>', True),
        ('<ul><li itemprop="doesNotShip">true<li>Other details</ul>', True),
        ('<ul><li itemprop="doesNotShip">false<li>Other details</ul>', False),
        ('<data itemprop="doesNotShip" value="true">Not available</data>', True),
        ('<span itemprop="doesNotShip"><b>false</b></span>', False),
        ('<data itemprop="doesNotShip" value="false">Available</data>', False),
    ]:
        sample = blocked.replace('<meta itemprop="doesNotShip" content="true">', tag)
        assert ("Check UK market" in pp.facts(URL, sample, TARGETS)["issues"]) == expected


def test_known_and_unsafe_links_never_reach_reader():
    links = [f"https://shop.{host}/products/decaf" for host in src.EXCLUDED]
    assert src.candidates(
        [
            *links,
            URL,
            URL + "?utm_source=test",
            URL + "#foo",
            "https://127.0.0.1/products/a",
            "https://host.local/admin/decaf",
            "http://example.com/products/decaf",
            "https://example.com/cart/decaf",
            "https://example.com:8443/products/decaf",
            "https://foo@example.com/products/decaf",
            "https://example.com/products/%2fdecaf",
            "https://example.com/comments/decaf",
            "https://example.com/products/decaf.pdf",
            None,
        ]
    ) == [URL]


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "::1", "10.0.0.1", "169.254.169.254", "::ffff:127.0.0.1"]
)
def test_no_mixed_private_dns(monkeypatch, address):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, 0, 0, "", (ip, 443)) for ip in ("1.1.1.1", address)],
    )
    with pytest.raises(ValueError, match="Non-public"):
        pp.public_address("example.com")


def test_no_redirect(monkeypatch):
    calls = []

    class Response:
        status = 302

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(pp.PublicHTTPS, "request", lambda self, *a, **kw: calls.append(a))
    monkeypatch.setattr(pp.PublicHTTPS, "getresponse", lambda self: Response())
    with pytest.raises(ValueError, match="direct"):
        pp.fetch(URL)
    assert calls == [("GET", "/products/decaf-10")]


def test_feedback_and_budgets():
    requests = []

    def plan(skill, payload):
        assert skill and "https:" not in json.dumps(payload)
        requests.append(payload)
        return f"UK decaf capsules {len(requests)}"

    def read(url):
        raise TimeoutError

    links = [f"https://shop{i // 3}.co.uk/products/decaf-{i}" for i in range(30)]
    run = src.investigate(plan, lambda _: links, read)
    assert run["status"] == "complete" and run["report"]["read"] == 0
    assert len({p["url"] for p in run["pages"]}) == 12
    assert [len(r["previous"]) for r in requests] == [0, 4, 8]
    assert all(r["issues"] == ["Timeout"] for r in requests[-1]["previous"])
    assert len(src.choose(links[:3], [], src.PASSES[0], TARGETS)) == 2
    assert src.reserve(run["rounds"], run["pages"], TARGETS) == []


def test_model_cannot_grant_reads_or_run_search_directly():
    run = src.investigate(
        lambda *_: URL, lambda _: pytest.fail("search"), lambda _: pytest.fail("read")
    )
    assert run["status"] == "incomplete" and not run["pages"]
    empty = src.investigate(
        lambda _, p: p["goal"][:20], lambda _: [], lambda _: pytest.fail("read")
    )
    assert empty["status"] == "incomplete" and len(empty["rounds"]) == 3


def test_search_adapters(monkeypatch):
    monkeypatch.setattr(src.sys, "stdin", StringIO(json.dumps(URL) + "\nnull\n"))
    assert src.lookup("decaf") == [URL]
    response = {
        "search_metadata": {"status": "Success", "id": "test"},
        "search_parameters": {"q": "decaf", "engine": "google", "hl": "en", "gl": "uk"},
        "organic_results": [{"link": URL}],
        "ads": [{"link": URL + "ads"}],
    }
    monkeypatch.setattr(google_answers, "request", lambda *_: response)
    assert src.organic("decaf", "test") == [URL]
    with pytest.raises(ValueError, match="Mismatched"):
        src.organic("other", "test")


def test_frozen_study_and_separate_diagnostic():
    data = study.records()
    result = study.score(**data)
    # Pin the complete source-discovery.json report reviewed in 1b815ad.
    assert digest(result) == "4f16442714d7a1dd4c2c4a67cad8db323800d29f64c7a90539849c1b87840415"
    assert result["calls"] == 3 and result["hosted"] + result["bridge"] == 6
    assert result["baseline"] == 2 and result["report"]["dependent"] == 13
    assert result["report"]["attempted"] + len(result["extra"]) == 12
    assert result["report"]["matched"] == [] and result["replay"]["matched"]
    assert (
        result["replay"]["gtin"] == CODE
        and "Offer marked out of stock" in result["replay"]["issues"]
    )
    prior = []
    for step in data["run"]["rounds"]:
        urls = src.choose(step["leads"], prior, step["task"], src.catalogue()[1])
        prior.extend({"url": u} for u in urls)
    assert {"url": result["replay"]["url"]} in prior
    assert not any(
        "/wiki/" in row["url"] or "best-nespresso-machine" in row["url"] for row in prior
    )


@pytest.mark.parametrize("change", ["link", "hash", "extra", "count"])
def test_reject_changed_transcript(change):
    data = study.records()
    if change == "link":
        data["run"]["rounds"][0]["chosen"][0] = URL
    elif change == "hash":
        data["microdata"]["digest"] = "wrong"
    elif change == "extra":
        data["diagnostic"].append(data["diagnostic"][0])
    else:
        data["run"]["report"]["dependent"] = 12
    with pytest.raises(ValueError):
        study.score(**data)


@pytest.mark.parametrize("variation", ["UK decaf", "uk  DECAF", "  UK decaf  "])
def test_duplicate_query_stops_before_lookup(variation):
    searches = []

    def search(query):
        searches.append(query)
        return []

    first = "UK  decaf"
    queries = iter([first, variation, "UK decaf"])
    run = src.investigate(lambda *_: next(queries), search)
    assert run["status"] == "incomplete" and searches == [first]
    assert run["rounds"][0]["query"] == first


def test_identity_replay_stays_in_review():
    result = src.review_queue([study.records()["microdata"]], TARGETS)[0]
    assert result["matched_product"] == TARGETS[CODE] and result["checks"]
    assert "Resolve" in result["next"]


@pytest.mark.parametrize(
    "denial",
    [
        "Nespresso Original is unsupported.",
        "Not compatible with Nespresso Vertuo or Nespresso Original.",
        "Neither pod that requires an adapter works with Nespresso Original.",
        "Neither pod which the retailer sells is compatible with Nespresso Original.",
        "Neither blend is at all compatible with Nespresso Original.",
        "Neither pack is fully compatible with Nespresso Original.",
        "Neither pack works reliably with Nespresso Original.",
        "Neither blend required for the tasting selection works with Nespresso Original.",
        "Neither blend needed for the tasting selection is compatible with Nespresso Original.",
        "Not compatible with Vertuo or purpose-built for Nespresso Original machines.",
        "Neither this blend nor the dark roast works with Nespresso Original.",
        "Neither of these blends is compatible with Nespresso Original.",
        "These capsules are not compatible with Vertuo or suitable for Nespresso Original machines.",
        "Not compatible with Vertuo, or designed for Nespresso Original machines.",
        "Not compatible with Nespresso Vertuo, nor does it work with Nespresso Original.",
        "Works with neither Vertuo nor Nespresso Original.",
        "Not compatible with Nespresso Vertuo, Tassimo or Nespresso Original.",
        "Not compatible with Nespresso Vertuo, Tassimo, Keurig or with Nespresso Original.",
        "Does not work with Nespresso Vertuo or with Nespresso Original.",
        "Not compatible with Nespresso Vertuo, nor with OriginalLine machines.",
        "Not compatible with Nespresso Vertuo and Original machines.",
        "Nespresso OriginalLine machines are excluded.",
        "Doesn't work with Nespresso Original.",
        "Unsupported on Nespresso Original machines.",
        "Nespresso Original isn't compatible.",
    ],
)
@pytest.mark.parametrize("scope", ["product", "offer"])
def test_original_denials_keep_the_barcode_but_block_the_alternative(denial, scope):
    p = product()
    (p if scope == "product" else p["offers"])["description"] = denial
    row = src.inspect(URL, TARGETS, lambda _: page(p))
    assert not row["original"] and "Check Original compatibility" in row["issues"]
    report = src.report([row], TARGETS)
    assert report["matched"] == [CODE] and not report["alternatives"]


@pytest.mark.parametrize("scope", ["product", "offer"])
@pytest.mark.parametrize(
    "text",
    [
        "Compatible with Nespresso Original. Not compatible with Nespresso Vertuo.",
        "Nespresso Original, not Vertuo.",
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
        "No UK shipping charges on this item.",
        "UK delivery excluded from our free shipping promotion. Standard UK shipping is available.",
        "UK delivery is unavailable under our free shipping promotion. Standard UK delivery is available.",
        "Not compatible with Nespresso Vertuo, compatible with Nespresso Original.",
        "Not compatible with Nespresso Vertuo, designed for Nespresso Original machines.",
        "Not compatible with Vertuo, suitable for Nespresso Original.",
        "Not compatible with Vertuo, made for use with Nespresso Original machines.",
        "Not compatible with Nespresso Vertuo but works with Nespresso Original.",
    ],
)
def test_uk_delivery_costs_and_other_machine_exclusions_do_not_disqualify(scope, text):
    p = product()
    if scope == "product":
        p["description"] += ". " + text
    else:
        p["offers"]["description"] = text
    row = src.inspect(URL, TARGETS, lambda _: page(p))
    assert not row["issues"] and row["original"]
    assert src.report([row], TARGETS)["alternatives"] == [CODE]


@pytest.mark.parametrize("linked", [False, True])
def test_recommended_product_cannot_conflict_with_the_bound_offer(linked):
    other = product()
    other["url"] = URL + "-related"
    offer = other["offers"]
    offer.update(url=other["url"], price="7.50")
    items = [product(), other]
    if linked:
        offer["@id"] = "#related"
        other["offers"] = {"@id": "#related"}
        items.append(offer)
    assert not pp.facts(URL, page(*items), TARGETS)["issues"]
    offer["url"] = URL
    result = pp.facts(URL, page(*items), TARGETS)
    assert result["gtin"] == CODE and result["issues"]

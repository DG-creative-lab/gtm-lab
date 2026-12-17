"""Synthetic merchant data only. Never call a merchant or a provider in tests."""

import json
from base64 import b64encode

import pytest

from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import merchant, uk_scan
from gtm_lab.plugins.ai_visibility import merchant_pages as pages
from gtm_lab.plugins.ai_visibility.merchant_pages import HOUSE, TASTER, TORRIE


def group():
    return {
        "@type": "ProductGroup",
        "brand": {"name": "Grind"},
        "url": TASTER,
        "hasVariant": [
            {
                "@type": "Product",
                "name": "10 Pod Box - House",
                "sku": "PODTRIAL-H",
                "url": TASTER + "?variant=100",
            },
            {
                "@type": "Product",
                "name": "10 Pod Box - House Decaf",
                "sku": "PODTRIAL-D",
                "url": HOUSE,
                "offers": {
                    "@type": "Offer",
                    "url": HOUSE,
                    "price": "4.75",
                    "priceCurrency": "GBP",
                    "availability": "https://schema.org/InStock",
                },
            },
        ],
    }


def html(data, buy="100"):
    return f"""<link rel="canonical" href="{TASTER}">
    <link rel="buy" href="/buy/{buy}:1?private=value">
    <link rel="ucp" href="/.well-known/ucp">
    <script type="application/ld+json">invalid</script>
    <script type="application/ld+json">{json.dumps({"@graph": [data]})}</script>"""


def test_page_identity_and_purchase_target_are_distinct():
    g = pages.inspect("grind", html(group()))
    v = pages.inspect("variant", html(group(), "40922412449849"))
    assert g["canonical"] == v["canonical"] == "Shared page"
    assert g["link"] == v["link"] == HOUSE and g["ucp"]
    assert g["buy"] == "House · PODTRIAL-H" and v["buy"] == "House Decaf · PODTRIAL-D"
    assert g["price"] == "4.75" and g["stock"] == "in_stock"
    assert "private" not in json.dumps(g)
    assert "not observed" in pages.landing({"pages": {"grind": v, "variant": v}})


@pytest.mark.parametrize(
    "issue", ["duplicate", "foreign", "blend", "price_range", "other_pack", "mismatch"]
)
def test_conflicting_product_cannot_supply_offer(issue):
    data = group()
    target = data["hasVariant"][1]
    if issue == "duplicate":
        data["hasVariant"].append(target)
    elif issue == "foreign":
        data["url"] = "https://elsewhere.example/"
    elif issue == "blend":
        target["name"] = "10 Pod Box - Dark Decaf"
    elif issue == "price_range":
        target["offers"]["@type"] = "AggregateOffer"
    elif issue == "other_pack":
        target["name"] = "20 Pod Box - House Decaf"
    else:
        target["offers"]["url"] = TASTER
    result = pages.inspect("grind", html(data))
    assert "error" in result and "price" not in result


def torrie_item():
    return {
        "@type": "Product",
        "name": "Decaf Pods",
        "sku": "WKB-250767",
        "brand": {"name": "Torrié"},
        "gtin13": "'5601487302882",
        "offers": {"@type": "Offer", "url": TORRIE, "price": 4.49, "priceCurrency": "GBP"},
    }


def torrie_record(item, **extra):
    product = {
        "slug": TORRIE.rsplit("/", 1)[-1],
        "linnworks_sku": item["sku"],
        "name": item["name"],
        "pack_size": 10,
        "pack_unit": "pods",
        **extra,
    }
    return "1e:" + json.dumps(product, ensure_ascii=False) + "\n"


def torrie_payload(item, *, split=False, binary=False, **extra):
    record = torrie_record(item, **extra)
    if binary:
        data = record.encode()
        boundary = data.index("é".encode()) + 1
        return flight_chunk(3, b64encode(data[:boundary]).decode()) + flight_chunk(
            3, b64encode(data[boundary:]).decode()
        )
    if split:
        return (
            flight_chunk(1, record[:2])
            + flight_chunk(1, record[2:51])
            + flight_chunk(1, record[51:])
        )
    return flight_chunk(1, record)


def flight_chunk(kind, data):
    return f"<script>self.__next_f.push({json.dumps([kind, data])})</script>"


def test_standalone_torrie_product():
    item = torrie_item()
    page = pages.inspect("torrie", html(item) + torrie_payload(item))
    assert page["gtin"] == "Leading apostrophe" and page["stock"] == "unknown"
    assert page["price"] == "4.49"
    assert "error" in pages.inspect("torrie", html(item))
    assert pages.barcode({"gtin13": "4006381333931"}) == "4006381333931"
    assert pages.barcode({"gtin13": "4006381333932"}) == "Invalid format"


@pytest.mark.parametrize("name", ["Decaf Pods", "Decaf Pods - Pack of 20"])
def test_related_product_cannot_supply_torrie_pack_evidence(name):
    item = {**torrie_item(), "name": name}
    unrelated = torrie_payload(item, linnworks_sku="OTHER-SKU")
    assert "error" in pages.inspect(
        "torrie", "<aside>Related product: 10 pods</aside>" + html(item) + unrelated
    )
    if "Pack of 20" in name:
        assert "error" in pages.inspect("torrie", html(item) + torrie_payload(item))


@pytest.mark.parametrize("tag", [b"T", b"o"])
@pytest.mark.parametrize("pack_size", [10, 20])
def test_torrie_reads_model_rows_after_byte_framed_rows(tag, pack_size):
    item = torrie_item()
    if pack_size == 20:
        item["description"] = "10 pods"
    content = "Torrié café\nmenu".encode() if tag == b"T" else b"\xff\n\x00"
    framed = b"2:" + tag + f"{len(content):x},".encode() + content
    prefix = flight_chunk(3, b64encode(framed[:-1]).decode()) + flight_chunk(
        3, b64encode(framed[-1:]).decode()
    )
    result = pages.inspect(
        "torrie", html(item) + prefix + torrie_payload(item, pack_size=pack_size)
    )
    if pack_size == 10:
        assert result["price"] == "4.49"
    else:
        assert "error" in result


def test_torrie_does_not_read_model_like_text_inside_a_byte_framed_row():
    item = {**torrie_item(), "description": "10 pods"}
    content = "Torrié café\n" + torrie_record(item, pack_size=20)
    framed = f"2:T{len(content.encode()):x},{content}"
    result = pages.inspect("torrie", html(item) + flight_chunk(1, framed))
    assert result["price"] == "4.49"


def test_torrie_cannot_verify_a_truncated_byte_framed_row():
    item = {**torrie_item(), "description": "10 pods"}
    result = pages.inspect("torrie", html(item) + flight_chunk(1, "2:Tff,incomplete"))
    assert "error" in result


def test_torrie_can_use_pack_evidence_on_its_own_product():
    item = {**torrie_item(), "description": "A box containing 10 home compostable capsules."}
    assert pages.inspect("torrie", html(item))["price"] == "4.49"


@pytest.mark.parametrize("binary", [False, True])
def test_torrie_pack_records_can_span_flight_chunks(binary):
    item = {**torrie_item(), "name": "Torrié Decaf Pods"}
    assert (
        pages.inspect("torrie", html(item) + torrie_payload(item, split=True, binary=binary))[
            "price"
        ]
        == "4.49"
    )

    item["description"] = "10 pods"
    conflict = torrie_payload(item, split=True, binary=binary, pack_size=20)
    assert "error" in pages.inspect("torrie", html(item) + conflict)


@pytest.mark.parametrize(
    "quantity",
    [
        "2 × 10 pods",
        "2x10 pods",
        "2 boxes of 10 pods",
        "10 pods x 2",
        "2 boxes, 10 pods each",
        "10 pods per box (2 boxes)",
        "Two boxes with 10 pods each",
        "Two 10-pod boxes",
        "2 10-pod boxes",
        "2 10‑pod boxes",
    ],
)
def test_torrie_rejects_a_multipack_even_with_single_box_storefront_data(quantity):
    item = {**torrie_item(), "name": f"Decaf Pods — {quantity}"}
    assert "error" in pages.inspect("torrie", html(item) + torrie_payload(item))


@pytest.mark.parametrize("quantity", ["10-pod box", "One 10‑pod box", "1 10-pod box"])
def test_torrie_accepts_a_single_box_with_a_pod_count(quantity):
    item = {**torrie_item(), "name": f"Decaf Pods — {quantity}"}
    assert pages.inspect("torrie", html(item))["price"] == "4.49"


@pytest.mark.parametrize(
    ("quantity", "multipack", "single_box"),
    [
        ("2 × 10 pods", "", False),
        ("2 boxes, 10 pods each", "", False),
        ("Two 10-pod boxes", "", False),
        ("2 10-pod boxes", "", False),
        ("10 pods", "2", False),
        ("1 × 10 pods", "", True),
        ("1 box, 10 pods", "", True),
        ("One 10‑pod box", "", True),
        ("1 10-pod box", "", True),
    ],
)
def test_feed_compares_a_single_box(quantity, multipack, single_box):
    content = (
        "id,title,link,price,availability,gtin,item_group_id,multipack\n"
        f'PODTRIAL-D,"Grind House Decaf {quantity}",{HOUSE},4.75 GBP,in_stock,4006381333931,g,{multipack}'
    )
    study = default_plugin().study
    study.merchant["pages"]["variant"]["gtin"] = "4006381333931"
    result = merchant.compare_feed(content, "grind", study.merchant)
    study.merchant["feeds"]["grind"] = result
    if single_box:
        assert not result["issues"]
        assert merchant.readiness(study)["feeds"]["grind"]["status"] == "Checked fields agree"
    else:
        assert "Multipack differs from the single box" in result["issues"]
        assert merchant.readiness(study)["feeds"]["grind"]["status"] == "Differences found"


def test_torrie_checks_conflicts_after_many_small_flight_chunks():
    item = {**torrie_item(), "description": "10 pods"}
    prefix = flight_chunk(1, '2:{"unrelated":true}\n' * 3) * 41
    conflict = torrie_payload(item, split=True, pack_size=20)
    assert "error" in pages.inspect("torrie", html(item) + prefix + conflict)


@pytest.mark.parametrize("previous_pack_check", [None, 1, 2])
def test_older_torrie_scan_requires_a_refresh_before_feed_comparison(
    monkeypatch, previous_pack_check
):
    study = default_plugin().study
    state = study.merchant
    state["origin"] = "Project scan"
    if previous_pack_check is not None:
        state["pack_check"] = previous_pack_check
    content = (
        "id,title,link,price,availability\n"
        f"WKB-250767,Torrié Decaf 10 pods,{TORRIE},4.49 GBP,in_stock"
    )
    assert "Recheck" in merchant.readiness(study)["pages"]["torrie"]["error"]
    assert (
        "Feed destination page unavailable"
        in merchant.compare_feed(content, "torrie", state)["unknown"]
    )

    monkeypatch.setattr(pages, "fetch_page", state["pages"].__getitem__)
    study.merchant = merchant.update(state, merchant.Action(revision="a", action="scan"))
    assert merchant.readiness(study)["pages"]["torrie"]["price"] == "4.49"
    assert merchant.compare_feed(content, "torrie", study.merchant)["page"] == "torrie"


@pytest.mark.parametrize("previous_pack_check", [None, 1, 2])
def test_feed_imports_with_an_older_pack_check_need_reimport(previous_pack_check):
    study = default_plugin().study
    study.merchant["feeds"]["grind"] = {
        "issues": [],
        "unknown": [],
        "page": "variant",
        "checked": study.merchant["checked"],
        "at": "2026-12-17T08:00:00Z",
    }
    if previous_pack_check is not None:
        study.merchant["feeds"]["grind"]["pack_check"] = previous_pack_check
    assert "Reimport" in merchant.readiness(study)["feeds"]["grind"]["status"]


def test_only_three_fixed_urls_and_no_following_links(monkeypatch):
    with pytest.raises(ValueError):
        uk_scan.fetch(HOUSE + "&redirect=1", merchant=True)
    assert not uk_scan.permitted(HOUSE) and not uk_scan.permitted(TORRIE)
    calls = []

    def fetch(url, *, merchant):
        calls.append(url)
        assert merchant
        if url == TORRIE:
            raise TimeoutError
        return html(group())

    monkeypatch.setattr(uk_scan, "fetch", fetch)
    checked = pages.scan()
    assert sorted(calls) == sorted(pages.PAGES.values())
    assert "error" in checked["pages"]["torrie"] and checked["pages"]["grind"]["price"] == "4.75"


def test_feed_drift_and_privacy():
    content = f"""id,title,link,price,availability,sku,gtin,notes
unrelated,Private product,https://elsewhere.example,4.75 GBP,in_stock,X,,Private
PODTRIAL-D,Dark Decaf 20 pods,{TASTER},3.75 GBP,out_of_stock,WRONG,123,Private"""
    result = merchant.compare_feed(content, "grind", merchant.initial())
    assert result["line"] == 3 and {
        "SKU differs",
        "Pack size differs",
        "Price or currency differs",
        "Availability differs",
        "Invalid feed GTIN",
        "Shared link omits House Decaf",
    } <= set(result["issues"])
    assert "Private" not in json.dumps(result)
    with pytest.raises(ValueError, match="Ambiguous"):
        merchant.feed_row(content + "\n" + content.splitlines()[-1], "grind")


@pytest.mark.parametrize("available", [True, False])
def test_feed_audit_uses_the_exact_destination(available):
    content = (
        "id,title,link,price,availability,item_group_id\n"
        f"PODTRIAL-D,Grind House Decaf 10 pods,{HOUSE},4.75 GBP,in_stock,example"
    )
    state = merchant.initial()
    state["pages"]["variant"] = (
        {**state["pages"]["variant"], "price": "5.75", "stock": "out_of_stock"}
        if available
        else {"error": "Page unavailable"}
    )
    result = merchant.compare_feed(content, "grind", state)
    if available:
        assert result["issues"] == ["Price or currency differs", "Availability differs"]
    else:
        assert not result["issues"] and "Feed destination page unavailable" in result["unknown"]
    state["feeds"]["grind"] = result
    study = default_plugin().study
    study.merchant = state
    feed = merchant.readiness(study)["feeds"]["grind"]
    assert feed["status"] == (
        "Differences found" if available else "Destination comparison unknown"
    )


def test_feed_imports_without_destination_evidence_need_reimport():
    study = default_plugin().study
    study.merchant["feeds"]["grind"] = {
        "issues": [],
        "unknown": [],
        "checked": study.merchant["checked"],
        "at": "2026-12-17T08:00:00Z",
    }
    assert "Reimport" in merchant.readiness(study)["feeds"]["grind"]["status"]


def test_torrie_export_and_gtin_conflict():
    content = f"id\ttitle\tlink\tprice\tavailability\tgtin\nWKB-250767\tTorrié Decaf 10 pods\t{TORRIE}?utm_source=test\t4.49 GBP\tin stock\t4006381333931"
    state = merchant.initial()
    result = merchant.compare_feed(content, "torrie", state)
    assert not result["issues"] and result["unknown"] == ["No usable page GTIN to compare"]
    state["pages"]["torrie"]["gtin"] = "5060574950210"
    assert "GTIN differs" in merchant.compare_feed(content, "torrie", state)["issues"]
    with pytest.raises(ValueError, match="No candidate"):
        merchant.feed_row(content, "grind")


def test_failed_refresh_preserves_state(monkeypatch):
    state = merchant.initial()
    monkeypatch.setattr(pages, "fetch_page", lambda key: {"error": "unavailable"})
    with pytest.raises(ValueError, match="retained"):
        merchant.update(state, merchant.Action(revision="a", action="scan"))
    assert state == merchant.initial()

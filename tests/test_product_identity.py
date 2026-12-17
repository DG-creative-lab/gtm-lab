"""Evidence boundaries for the UK decaf pod resolver."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import uk_scan
from gtm_lab.plugins.ai_visibility.discovery import Board, Check, Evidence
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.identity import (
    Variant,
    compare,
    gtin_key,
    listings,
    resolution_report,
    validate_gtin,
)

HOUSE = "5060574950212"


@pytest.mark.parametrize(
    "value", ["00000000", "5060574950211", "506057495021", "abc", "５０６０５７４９５０２１２"]
)
def test_reject_bad_codes(value):
    with pytest.raises(ValueError):
        validate_gtin(value)


def test_key_preserves_leading_zero_and_ignores_merchant_codes():
    assert gtin_key(validate_gtin(HOUSE)) == gtin_key(validate_gtin("0" + HOUSE))
    a, b, *_ = listings(default_plugin().study.board)
    assert compare(a, {**b, "sku": "660251"})["state"] == "unresolved"
    assert compare(a, {**b, "gtin": "0" + HOUSE})["state"] == "match"
    assert compare(a, {**b, "gtin": "0" + HOUSE, "pack": None})["state"] == "unresolved"
    assert compare(a, {**b, "gtin": "4006381333931"})["state"] == "different"
    assert compare(a, {**b, "gtin": HOUSE, "pack": 30})["state"] == "conflict"
    assert compare(a, {**b, "gtin": HOUSE, "blend": "Dark decaf"})["state"] == "conflict"


def test_retail_identifiers_and_retailer_offers_are_distinct():
    board = default_plugin().study.board
    waitrose, ocado, peeko, house, dark, bulk, other = listings(board)
    assert waitrose["product_id"] == peeko["product_id"] == "gtin:0" + HOUSE
    assert ocado["product_id"] is None
    assert waitrose["availability"] != peeko["availability"]
    assert compare(waitrose, peeko)["state"] == "match"
    assert compare(waitrose, ocado)["state"] == "unresolved"
    assert compare(house, dark)["reason"] == "The listings differ in blend."
    assert compare(house, bulk)["reason"] == "The listings differ in pack size."
    assert compare(house, other)["state"] == "different"
    assert not resolution_report(board, "Are Tesco and Lidl the same product?", True).get(
        "comparison"
    )
    assert (
        resolution_report(board, "House vs Dark 30 pods", True)["comparison"]["state"]
        == "different"
    )


def test_reviewed_and_extracted_identifier_disagreement_blocks_grouping():
    board = default_plugin().study.board
    pages = list(board.pages)
    pages[2] = pages[2].model_copy(
        update={
            "check": Check(
                at="2026-12-17", status="Read", digest="test-fixture", barcodes=["4006381333931"]
            )
        }
    )
    a, _, b, *_ = listings(Board(pages=pages))
    assert a["product_id"] is None and b["product_id"] is None
    assert compare(a, b)["state"] == "conflict"
    pages[2] = board.pages[2]
    f = pages[3].finding.model_copy(
        update={"match": "Named blend", "variants": [Variant(blend="Dark decaf", gtin=HOUSE)]}
    )
    pages[3] = pages[3].model_copy(update={"finding": f})
    assert all(row["conflict"] for row in listings(Board(pages=pages))[:3])


def test_reject_duplicate_identifiers_within_page():
    with pytest.raises(ValidationError):
        Evidence(
            kind="Brand",
            match="Named blend",
            note="Two variant page",
            variants=[
                Variant(blend="House decaf", gtin=HOUSE),
                Variant(blend="Dark decaf", gtin="0" + HOUSE),
            ],
        )


def test_primary_barcodes_are_bound_to_the_page_and_variant():
    product = {"id": "123", "brand": "Grind", "barCodes": [HOUSE, "invalid"]}
    raw = json.dumps(
        {"props": {"pageProps": {"product": product, "related": [{"barCodes": ["4006381333931"]}]}}}
    )
    url = "https://www.waitrose.com/ecom/products/decaf-pods/123"
    assert uk_scan.primary_barcodes(url, [raw]) == [HOUSE]
    assert not uk_scan.primary_barcodes(url + "4", [raw])
    marker = "Shopify.current_product = Object.assign({}, "
    data = {"handle": "decaf-pods", "variants": [{"barcode": HOUSE}]}
    link = "https://peeko.co.uk/products/decaf-pods"
    assert uk_scan.primary_barcodes(link, [marker + json.dumps(data) + ");"]) == [HOUSE]
    data["variants"].append({"barcode": HOUSE})
    assert not uk_scan.primary_barcodes(link, [marker + json.dumps(data) + ");"])


def test_prior_scan_keeps_its_digest_and_operator_reviews():
    raw = json.loads(Path("data/pilots/grind-uk-coverage-v1.json").read_text())
    original = Board.model_validate({k: raw[k] for k in ("indexes", "pages")})
    assert original.stamp == raw["revision"]
    study = Study(default_plugin().study.data, discovery=original.model_dump_json())
    assert study.stored_stamp == raw["revision"] and study.board.stamp != study.stored_stamp
    assert listings(study.board)[0]["gtin"] == HOUSE
    raw["pages"][2]["finding"]["reviewer"] = "Operator"
    prior = Board.model_validate({k: raw[k] for k in ("indexes", "pages")})
    updated = Study(default_plugin().study.data, discovery=prior.model_dump_json())
    assert not listings(updated.board)[0]["gtin"]

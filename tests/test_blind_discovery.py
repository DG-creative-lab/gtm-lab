import asyncio
import json
from hashlib import sha256
from urllib.error import HTTPError

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.blind_score import BRIEF, REFERENCE, dashboard, score
from gtm_lab.plugins.ai_visibility.retail import waitrose
from gtm_lab.plugins.ai_visibility.retail.agent import SKILL, Brief, admit, investigate, reasons
from gtm_lab.plugins.ai_visibility.validation import digest

BRAND = Brief.model_validate_json(BRIEF.read_text())
SKU = "123456-1-2"
URL = waitrose.SITE + "/ecom/products/example-spaghetti/" + SKU
NAME = "Example Spaghetti"


def read(name):
    return json.loads(REFERENCE.with_name(name + ".json").read_text())


def html(payload):
    data = {"props": {"pageProps": payload}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


def search(url):
    assert url == waitrose.SITE + "/ecom/shop/search?searchTerm=spaghetti"
    row = {
        "name": NAME,
        "id": SKU,
        "weights": {"sizeDescription": "500g"},
        "pricing": {"displayPrice": "£2.25"},
    }
    return f'<a href="https://example.org/{SKU}"></a><a href="{URL}"></a>' + html(
        {
            "response": {
                "products": {"123456": row},
                "criteria": {"searchTerm": "spaghetti"},
                "content": [
                    {
                        "childComponents": [
                            {
                                "resourceType": "structure/customersearchgrid",
                                "childComponents": [{"lineNumber": "123456"}],
                            }
                        ]
                    }
                ],
            }
        }
    )


def product(url, *, currency="GBP", price="2.25", stock="InStock", sku=SKU):
    assert url == URL
    offer = {
        "price": price,
        "priceCurrency": currency,
        "availability": "https://schema.org/" + stock,
    }
    schema = {"@type": "Product", "name": NAME, "mpn": "123456", "offers": offer}
    sale = {
        "price": {"currencyCode": "GBP", "amount": "2.25"},
        "quantity": {"quantity": 1, "uom": "C62"},
    }
    item = {
        "id": sku,
        "name": NAME,
        "size": "500g",
        "lineNumber": "123456",
        "categories": [],
        "pricing": {"currentSaleUnitRetailPrice": sale, "displayPrice": "£2.25"},
        "contents": {"ingredients": "Dried durum wheat"},
    }
    return f'<script type="application/ld+json">{json.dumps(schema)}</script>' + html(
        {"product": item}
    )


@pytest.mark.parametrize(
    "change,problem",
    [
        ({"size": "1kg"}, "Wrong pack"),
        ({"size": "2 x 250g"}, "Wrong pack"),
        ({"pence": 226}, "Above ceiling"),
        ({"name": "Fieldstone Pantry Spaghetti"}, "Target product"),
        ({"name": "Fresh Spaghetti"}, "Check plain"),
        ({"name": "Wholewheat Spaghetti"}, "Check plain"),
        ({"name": "Bucatini"}, "Check plain"),
        ({"name": "Spaghetti Sauce"}, "Check plain"),
    ],
)
def test_scope(change, problem):
    hit = waitrose.listings(search(waitrose.search_url("spaghetti")))[SKU]
    page = waitrose.detail(hit, product(URL))
    assert not reasons(BRAND, page)
    assert problem in reasons(BRAND, page | change)[0]


@pytest.mark.parametrize(
    "change,problem",
    [
        ({"currency": "EUR"}, "Check currency"),
        ({"price": "2.20"}, "Price conflict"),
        ({"stock": "OutOfStock"}, "Stock unconfirmed"),
        ({"sku": "999-3-3"}, "Unexpected page"),
    ],
)
def test_inspection_holds_disagreements(change, problem):
    s = waitrose.Session(search, lambda url: product(url, **change))
    assert "error" in s.inspect_products([SKU])
    assert len(s.search_products("spaghetti")["results"]) == 1
    s.inspect_products([SKU])
    assert problem in admit(BRAND, [SKU], s.pages)[SKU][0]


def test_saved_query_never_falls_back_or_follows_arbitrary_links():
    saved = read("search")

    def deny(_):
        pytest.fail("Unexpected web search")

    reads = []

    def fail(url):
        reads.append(url)
        raise TimeoutError("private detail")

    s = waitrose.Session(deny, fail, saved=saved)
    assert "error" in s.search_products("pasta")
    assert "error" in s.search_products("spaghetti&url=x")
    rows = s.search_products("spaghetti")["results"]
    assert len(rows) == 40 and "url" not in rows[0]
    assert "error" in s.search_products("spaghetti")
    ids = list(s.hits)
    assert "error" in s.inspect_products([URL])
    s.inspect_products([ids[0], ids[0]])
    s.inspect_products(ids[:12])
    assert s.pages[ids[0]]["issues"] == ["Timeout"]
    assert "error" in s.inspect_products(ids[12:13])
    assert len(reads) == len(set(reads)) == 12
    saved["products"][0]["url"] = "https://example.org/" + ids[0]
    with pytest.raises(ValueError):
        waitrose.Session(saved=saved)


def test_distinguish_bad_html_and_http_failure():
    def blocked(url):
        raise HTTPError(url, 403, "secret", {}, None)

    assert waitrose.Session(blocked).search_products("spaghetti")["error"] == "HTTP 403"
    assert "Unexpected page" in waitrose.Session(lambda _: "").search_products("spaghetti")["error"]


@pytest.mark.parametrize("available", [True, False])
def test_agent_uses_only_brief_and_two_tools(available):
    steps = []

    def respond(messages, info):
        steps.append(len(messages))
        if len(steps) == 1:
            assert {t.name for t in info.function_tools} == {"search_products", "inspect_products"}
            initial = str(messages) + str(info.instructions)
            assert "Fieldstone Pantry" in initial
            assert all(row["id"] not in initial for row in read("reference")["rows"])
            tool, args = "search_products", {"query": "spaghetti"}
        elif len(steps) == 2:
            tool, args = "inspect_products", {"ids": [SKU]}
        else:
            tool, args = (
                info.output_tools[0].name,
                {"selected_ids": [SKU, SKU, "unseen"], "limitations": "example"},
            )
        return ModelResponse(parts=[ToolCallPart(tool, args)])

    s = waitrose.Session(search, product if available else lambda _: "")
    run = asyncio.run(investigate(BRAND, FunctionModel(respond), s))
    assert len(run["calls"]) == 3
    assert run["admission"]["unseen"] == ["No inspected listing"]
    if available:
        assert run["status"] == "complete" and run["admission"][SKU] == []
    else:
        assert run["status"] == "incomplete" and run["admission"][SKU]


def test_saved_runs_reproduce_dashboard_and_miss():
    live = read("live")
    assert not live["pages"] and not live["selected"]
    with pytest.raises(ValueError):
        score(live)
    run = read("diagnostic")
    assert sha256(SKILL.read_bytes()).hexdigest() == run["skill"]
    result = score(run)
    m = result["metrics"]
    assert result["unsupported"] == result["failed_reads"] == []
    assert m["proposed"]["precision"] == m["proposed"]["recall"] == 1
    assert m["admitted"]["precision"] == 1 and m["admitted"]["recall"] == 0.75
    assert m["admitted"]["missed"] == ["008974-4285-4286"]
    # Pin the complete terra-blind.json report reviewed in 1b815ad.
    assert digest(dashboard()) == "87303772a245c03c5fb312b2d9d7387dc70e144208e0f1d146efb7830188138b"


def test_unknowns_duplicates_and_exclusions():
    run = read("diagnostic")
    run["selected"] += run["selected"] + ["unknown", "731372-785078-785079"]
    run["admission"] = admit(BRAND, run["selected"], run["pages"], policy="v1")
    result = score(run)
    m = result["metrics"]["proposed"]
    assert m["precision"] == 0.8 and m["lower_bound"] == 4 / 6
    assert m["unknown"] == result["unsupported"] == ["unknown"]
    assert m["false_positives"] == ["731372-785078-785079"]


@pytest.mark.parametrize("field", ["brief", "calls", "searches", "pages", "admission"])
def test_reject_changed_or_inconsistent_record(field):
    run = read("diagnostic")
    if field == "calls":
        run[field] *= 2
    elif field == "searches":
        run[field][0]["ids"].pop()
    elif field == "pages":
        next(iter(run[field].values()))["id"] = "forged"
    else:
        run[field] = {}
    with pytest.raises(ValueError):
        score(run)


@pytest.mark.parametrize(
    "change,accepted",
    [
        ({}, True),
        ({"storage": "Protect from moisture."}, True),
        ({"storage": "Store in a cool dry place."}, True),
        ({"storage": "Keep refrigerated, avoid damp places"}, False),
        ({"storage": "Keep chilled even when dry"}, False),
        ({"category": []}, False),
        ({"ingredients": "Durum wheat, egg, spinach"}, False),
        ({"description": "Not dried"}, False),
        ({"storage": ""}, False),
        ({"name": "Fresh egg spaghetti"}, False),
    ],
)
def test_ambient_durum_requires_corroboration(change, accepted):
    original = read("diagnostic")["pages"]["008974-4285-4286"]
    assert (not reasons(BRAND, original | change)) == accepted


def test_legacy_search_joins_only_grid_members_without_script_execution():
    data = {
        "entities": {
            "products": {
                "123456": {
                    "id": SKU,
                    "name": "Cook's Spaghetti",
                    "size": "500g",
                    "displayPrice": "£1.95",
                },
                "999": {"name": "Unrelated", "id": "999-1-2"},
            }
        },
        "searchAndBrowse": {
            "products": [{"searchProduct": "123456"}],
            "request": {
                "body": {"customerSearchRequest": {"queryParams": {"searchTerm": "spaghetti"}}}
            },
        },
    }
    encoded = json.dumps(data).replace("'", "\\'")
    body = f"""<a href="{URL}"></a><a href="/ecom/products/other/999-1-2"></a><script nonce="x">window.__PRELOADED_STATE__ = JSON.parse('{encoded}');</script>"""
    assert waitrose.listings(body, "spaghetti") == {
        SKU: {"id": SKU, "name": "Cook's Spaghetti", "url": URL, "size": "500g", "price": "£1.95"}
    }
    with pytest.raises(ValueError):
        waitrose.listings(body, "other")
    with pytest.raises(ValueError):
        waitrose.listings(body + body, "spaghetti")

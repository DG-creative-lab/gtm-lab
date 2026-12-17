"""Decision invariants use miniature public pages. No search, live model or catalogue required."""

import asyncio
import json
from html import escape

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations import adaptive as audit
from evaluations.blind_score import BRIEF, score
from evaluations.retrieval_strategy import DATA, dashboard
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, admit, investigate
from gtm_lab.plugins.ai_visibility.retail.selection import Session, choose
from gtm_lab.plugins.ai_visibility.retail.souschef import SITE, pack
from gtm_lab.plugins.ai_visibility.validation import digest

BR = Brief.model_validate_json(BRIEF.with_name("blind-salt.json").read_text())


def card(n, search=False):
    data = escape(
        json.dumps(
            {
                "title": f"Brand {n} Salt, 125g",
                "price": "5.50" if n in (1, 20) else "8.20",
                "variant": n + 10,
            }
        )
    )
    suffix = "?_pos=1" if search else ""
    return f'<div data-module="product-card" data-sku="ID{n}" data-product-data="{data}"><a href="/products/item-{n}{suffix}">item</a></div>'


def pages(url):
    if url == SITE + "/search?q=salt":
        return '<title>Search for "salt"</title><a href="/collections/salt">Salt</a>' + card(
            0, True
        )
    assert url == SITE + "/collections/salt"
    return f'<link rel="canonical" href="{url}"><link rel="next" href="{url}?page=2">' + "".join(
        card(i) for i in range(1, 42)
    )


def listing(url):
    assert url == SITE + "/products/item-20"
    name = "Brand 20 Salt, 125g"
    obj = {
        "@type": "Product",
        "url": url,
        "name": name,
        "sku": "ID20",
        "description": "Ingredients: Sea salt",
        "offers": [
            {
                "@type": "Offer",
                "url": url,
                "name": name,
                "priceCurrency": "GBP",
                "price": "5.50",
                "availability": "https://schema.org/InStock",
            }
        ],
    }
    return f'<script type="application/ld+json">{json.dumps(obj)}</script>'


def test_cached_batch_costs_a_step_and_does_not_grant_future_rights():
    fetched = []

    def read(url):
        fetched.append(url)
        return pages(url)

    s = Session(BR, search_reader=read, page_reader=listing)
    assert s.retrieve_next()["action"] == "search"
    first = s.retrieve_next()
    assert first["action"] == "category" and first["withheld"] == 23
    assert "ID20" not in str(first) and "ID20" not in s.hits
    assert "error" in s.inspect_products(["ID20"])
    last = s.retrieve_next()
    assert last["action"] == "continue" and last["withheld"] == 5
    assert last["results"][0]["id"] == "ID19" and last["results"][-1]["id"] == "ID36"
    assert "ID37" not in s.hits and "stop" in s.retrieve_next()
    assert len(s.searches) == 3 and len(fetched) == 2
    assert not s.inspect_products(["ID20"])["listings"][0]["issues"]


@pytest.mark.parametrize(
    "new,repeat,yield_count,hidden,expected",
    [
        (10, 8, 1, 15, "continue"),
        (9, 9, 1, 15, "refine"),
        (13, 5, 0, 20, "refine"),
        (9, 9, 0, 0, "refine"),
        (10, 8, 1, 0, "page"),
        (10, 8, 12, 0, "stop"),
    ],
)
def test_yield_overlap_and_capacity(new, repeat, yield_count, hidden, expected):
    event = {
        "source": "/collections/salt",
        "page": 1,
        "term": "",
        "query": "route-1",
        "added": new,
        "overlap": repeat,
        "new_candidates": yield_count,
        "withheld": hidden,
        "candidates": list(range(yield_count)),
        "routes": {"route-2": {"source": "salt", "page": 2}},
    }
    assert choose(BR, [event]).action == expected


def test_failures_charge_steps_and_unknown_route_stops():
    def fail(url):
        raise TimeoutError()

    s = Session(BR, search_reader=fail)
    assert s.retrieve_next()["error"] == "Timeout"
    assert s.retrieve_next()["action"] == "refine"
    assert "stop" in s.retrieve_next()
    assert len(s.searches) == 2


def test_model_loop_does_not_see_labels_or_steer_arbitrary_urls():
    def model(messages, info):
        initial = str(messages) + str(info.instructions)
        assert "EN0002" not in initial and "reference.json" not in initial
        assert {t.name for t in info.function_tools} == {"retrieve_next", "inspect_products"}
        n = len(messages) // 2
        if n < 3:
            assert "ID20" not in initial
            return ModelResponse(parts=[ToolCallPart("retrieve_next", {})])
        if n == 3:
            return ModelResponse(parts=[ToolCallPart("inspect_products", {"ids": ["ID20"]})])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name, {"selected_ids": ["ID20"], "limitations": "Sample"}
                )
            ]
        )

    run = asyncio.run(
        investigate(BR, FunctionModel(model), Session(BR, search_reader=pages, page_reader=listing))
    )
    assert run["status"] == "complete" and run["coverage"]["withheld"] == 5
    assert run["coverage"]["supported"] == ["ID20"]
    audit.validate(run)
    run["searches"][2]["offset"] = 0
    with pytest.raises(ValueError):
        audit.validate(run)


@pytest.mark.parametrize(
    "field,value", [("action", "continue"), ("reason", "known answer"), ("query", "salt 500g")]
)
def test_recorded_policy_cannot_be_rewritten(field, value):
    run = json.loads((DATA / "live.json").read_text())
    run["searches"][-1][field] = value
    with pytest.raises(ValueError, match="selector decision"):
        score(run)


def test_frozen_runs_and_post_run_controls():
    d = dashboard()
    # Pin the complete retrieval-strategy.json report reviewed in 1b815ad.
    assert digest(d) == "3169272543c786fc5c55fcdeef7df5b174ea8b73ba1ee0cb53138c67fe4b3957"
    assert d["live"]["selected"] == "refine" and d["replay"]["selected"] == "continue"
    assert d["admitted"]["hits"] == d["admitted"]["total"] == 5
    assert [e["gains"] for e in d["live"]["steps"]] == [3, 0, 2]
    assert {r["action"]: r["hits"] for r in d["replay"]["comparison"]} == {
        "refine": 6,
        "continue": 6,
        "page": 5,
    }
    assert d["recheck"]["held"] == ["DG0122"]
    assert len(d["recheck"]["normalised"]) == 3
    run = json.loads((DATA / "live.json").read_text())
    assert admit(BR, run["selected"], run["pages"], policy="v3") == run["admission"]


@pytest.mark.parametrize(
    "label,expected",
    [("1kg", "1000g"), ("0.125 kg", "125g"), ("2 x 125g", ""), ("1kg + 125g", ""), ("0.3g", "")],
)
def test_single_mass(label, expected):
    assert pack(label) == expected


def test_next_page_stays_on_its_source_when_names_collide():
    routes = {
        "route-1": {"source": "salt", "page": 2, "kind": "search"},
        "route-2": {"source": "salt", "page": 2, "kind": "collection"},
    }
    event = {
        "query": "route-3",
        "source": "/collections/salt",
        "term": "",
        "page": 1,
        "routes": routes,
        "withheld": 0,
        "new_candidates": 1,
        "added": 5,
        "overlap": 1,
    }
    assert choose(BR, [event]).query == "route-2"

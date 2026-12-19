"""Independent fixtures for evidence scope, retrieval, offer and claim attribution."""

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from gtm_lab.adapters import web_experiment as provider
from gtm_lab.plugins.ai_visibility import investigation as inv
from gtm_lab.plugins.ai_visibility import listing_checks as checks

BASE = "https://retailer.example/products/"
BRIEF = {
    "brand": "Field",
    "item": "Pocket binoculars",
    "market": "IE",
    "audience": "Never share this",
}
WEB = {
    "id": str(uuid4()),
    "origin": "web",
    "status": "accepted",
    "prompt": "Small binoculars for travelling?",
    "text": "Try **Delta** first because it folds. [Ad](https://other.example/products/ad)",
    "sources": [BASE + "unrelated", BASE + "delta"],
    "time": "2026-01-02",
}
FACT = {
    "first": "Delta",
    "answer_quote": "Try Delta first because it folds.",
    "explanation": "The answer cites folding.",
    "gap": "Field absent from the answer.",
    "alternative": "Seller coverage",
    "hypothesis": "Folded size visibility matters.",
    "test": "Randomise showing the same dimensions above or below the fold on identical cards.",
    "metric": "First pick share",
    "falsifier": "No increase in paired trials.",
    "checks": [
        {"source": "S2", "role": "first", "quote": "Delta folds", "finding": "Folding stated."},
        {
            "source": "F1",
            "role": "target",
            "quote": "Field optics",
            "finding": "No folded dimensions visible.",
        },
    ],
}


def page(name, url, offers=None):
    product = {
        "@type": "Product",
        "name": name,
        "url": url,
        "offers": offers
        or {
            "@type": "Offer",
            "price": "19.00",
            "priceCurrency": "EUR",
            "availability": "https://schema.org/InStock",
        },
    }
    return f'<title>{name}</title><h1>{name}</h1><script type="application/ld+json">{json.dumps(product)}</script>'


def test_exact_offer_only():
    url = BASE + "delta"
    offer = checks.extract(url, page("Delta", url))["offer"]
    assert offer == {"currency": "EUR", "price": "19.00", "availability": "InStock"}
    assert checks.extract(url, page("Other", BASE + "other"))["offer"] is None
    assert (
        checks.extract(
            url,
            page("Delta", url, {"@type": "AggregateOffer", "price": "15", "priceCurrency": "EUR"}),
        )["offer"]
        is None
    )
    assert (
        checks.extract(
            url, page("Delta", url, [{"@type": "Offer", "price": "15", "priceCurrency": "EUR"}] * 2)
        )["offer"]
        is None
    )


def test_investigation_requires_acceptance_and_reconfirmation():
    active = SimpleNamespace(data=SimpleNamespace(brief=BRIEF))
    data = {
        "action": "investigate",
        "run": WEB["id"],
        "slot": "p",
        "prompt": WEB["prompt"],
        "revision": "0" * 64,
        "approved": True,
    }
    action = inv.Investigate.model_validate(data)
    for invalid in [None, False, 1, "true"]:
        with pytest.raises(ValueError):
            inv.Investigate.model_validate(data | {"approved": invalid})
    pending = inv.reserve(active, action, WEB)
    for previous in [
        None,
        WEB | {"id": str(uuid4())},
        WEB | {"status": "review"},
        WEB | {"status": "rejected"},
        WEB | {"investigation": pending},
        WEB | {"investigation": pending | {"status": "failed"}},
    ]:
        with pytest.raises(ValueError):
            inv.reserve(active, action, previous)
    retry = action.model_copy(update={"retry_of": pending["id"]})
    assert (
        inv.reserve(active, retry, WEB | {"investigation": pending | {"status": "failed"}})["id"]
        != pending["id"]
    )
    with pytest.raises(ValueError):
        inv.reserve(active, retry, WEB | {"investigation": pending | {"status": "complete"}})


def test_autonomous_reads_are_bounded_and_independent(monkeypatch):
    calls = []
    visits = []

    async def find(key, prompt):
        assert "Field" in prompt and "Delta" not in prompt and "Never share" not in prompt
        assert WEB["prompt"] in prompt
        calls.append("search")
        return {
            "sources": [
                BASE + "field",
                BASE + "delta",
                BASE + "three",
                BASE + "four",
                BASE + "five",
            ]
        }

    def read(url):
        visits.append(url)
        if url.endswith("unrelated"):
            raise ValueError("Inaccessible")
        return page("Delta folds" if url.endswith("delta") else "Field optics", url)

    async def assess(key, skill, facts, schema):
        calls.append("assess")
        assert "Delta" not in skill and "Field" not in skill
        assert "Never share" not in str(facts)
        assert facts["page_checks"][0]["status"] == "unresolved"
        assert facts["page_checks"][1]["id"] == "S2"
        assert facts["page_checks"][5]["id"] == "F1"
        return FACT

    monkeypatch.setattr(provider, "search", find)
    monkeypatch.setattr(provider, "assess", assess)
    monkeypatch.setattr(checks.public_pages, "fetch", read)
    result = asyncio.run(
        inv.investigate(
            "test", BRIEF, WEB | {"sources": WEB["sources"] + [BASE + str(i) for i in range(3)]}, {}
        )
    )
    assert calls == ["search", "assess"]
    assert len(set(visits)) == len(visits) == 8 and all(url.startswith(BASE) for url in visits)
    assert result["status"] == "complete" and "First recommendation · Delta" in inv.narrative(
        result
    )
    assert result["analysis"]["checks"][1]["role"] == "target"


def test_no_pages_abstains(monkeypatch):
    async def fail(*args):
        raise provider.SearchFailure("No evidence")

    monkeypatch.setattr(provider, "search", fail)
    monkeypatch.setattr(
        provider, "assess", lambda *args: pytest.fail("No paid assessment without pages")
    )
    result = asyncio.run(
        inv.investigate(
            "test",
            BRIEF,
            WEB
            | {
                "sources": [
                    "http://localhost/products/test",
                    "https://site.example/checkout",
                    "https://site.example/products/cart/x",
                ]
            },
            {},
        )
    )
    assert result["status"] == "failed" and result["pages"] == [] and "analysis" not in result


@pytest.mark.parametrize(
    "change",
    [
        {"first": "Unrelated"},
        {"answer_quote": "Delta wins on price"},
        {"metric": ""},
        {"test": "https://made-up.example"},
        {"falsifier": ""},
        {"checks": [FACT["checks"][0] | {"quote": "made up"}]},
        {"checks": [FACT["checks"][0] | {"source": "S1"}]},
    ],
)
def test_rejects_unsupported_claims(change):
    pages = [
        {"id": "S2", "status": "read", "excerpt": "Delta folds"},
        {"id": "F1", "status": "read", "excerpt": "Field optics"},
    ]
    with pytest.raises(ValueError):
        inv.validate(FACT | change, FACT["answer_quote"], pages)


def test_replay_flags_off_size_target_and_preserves_provider_record():
    page = {"id": "F1", "excerpt": "Travel bottle available in 1.5L and 2 L."}
    web = {
        "prompt": "A 1 litre travel bottle",
        "investigation": {"status": "complete", "notes": [], "analysis": FACT, "pages": [page]},
    }
    report = inv.review(web)["investigation"]
    assert any("capacity differs" in n for n in report["notes"])
    assert any("selected variant" in n for n in report["notes"])
    assert web["investigation"]["notes"] == []
    assert inv.volumes("500 ml") == inv.volumes("0.5 litres")
    assert not inv.volumes("4 person tent")


def test_structured_assessment_requests_no_tools_or_history(monkeypatch):
    async def complete(key, payload):
        assert key == "stub"
        assert "tools" not in payload and payload["max_tokens"] == 2200
        assert payload["response_format"]["json_schema"]["strict"]
        assert [m["role"] for m in payload["messages"]] == ["system", "user"]
        assert json.loads(payload["messages"][1]["content"]) == {"current": "facts"}
        return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(FACT)}}]}

    monkeypatch.setattr(provider, "completion", complete)
    result = asyncio.run(
        provider.assess(
            "stub", inv.INSTRUCTIONS, {"current": "facts"}, inv.Analysis.model_json_schema()
        )
    )
    assert result == FACT

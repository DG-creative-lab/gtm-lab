"""Independent fixtures for evidence scope, retrieval, offer and claim attribution."""

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from gtm_lab.adapters import web_experiment as provider
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness.ports import EvidenceQuestion, Question
from gtm_lab.plugins.ai_visibility import generation, routing
from gtm_lab.plugins.ai_visibility import investigation as inv
from gtm_lab.plugins.ai_visibility import listing_checks as checks
from gtm_lab.plugins.ai_visibility.tools import handlers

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


@pytest.mark.parametrize(
    ("host", "terms", "verified"),
    [
        ("shop.example.co.uk", {"priceValidUntil": "2026-08-12"}, False),
        ("shop.example.co.uk", {"availabilityEnds": "2026-08-13T00:15:00"}, False),
        ("shop.example.co.uk", {"validFrom": "2026-08-13"}, True),
        ("shop.example.co.uk", {"availabilityStarts": "2026-08-13T00:15:00"}, True),
        ("shop.example", {"priceValidUntil": "2026-08-12"}, False),
        ("shop.example", {"availabilityStarts": "2026-08-12T23:15:00"}, False),
        ("shop.example", {"priceValidUntil": "2026-08-13"}, True),
        ("shop.example", {"availabilityEnds": "2026-08-12T23:45:00+00:00"}, True),
        ("shop.example.co.uk", {"availabilityEnds": "2026-08-12T23:45:00+00:00"}, True),
    ],
)
def test_offer_bounds_use_the_listing_calendar(host, terms, verified, monkeypatch):
    class ReadClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 8, 12, 23, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(checks, "datetime", ReadClock)
    url = f"https://{host}/products/delta"
    offer = {"@type": "Offer", "price": "14", "priceCurrency": "GBP", **terms}
    result = checks.extract(url, page("Delta", url, offer))
    assert result["status"] == "read"
    assert (result["offer"] is not None) == verified


@pytest.mark.parametrize(
    "terms",
    [
        {"priceValidUntil": "2021-01-01", "availabilityEnds": "2021-01-01"},
        {"validFrom": "2099-01-01"},
        {"validForMemberTier": {"@id": "https://retailer.example/membership/gold"}},
        {"eligibleQuantity": {"@type": "QuantitativeValue", "minValue": 6}},
        {"priceSpecification": {"@type": "UnitPriceSpecification", "billingDuration": "P1M"}},
    ],
)
def test_unverified_offer_leaves_visible_page_evidence(terms):
    url = BASE + "delta"
    offer = {
        "@type": "Offer",
        "price": "14.00",
        "priceCurrency": "GBP",
        "availability": "https://schema.org/InStock",
        **terms,
    }
    html = page("Delta", url, offer) + "<p>Currently sold out. Current price £25.</p>"
    captured = checks.extract(url, html)
    assert captured["status"] == "read" and captured["offer"] is None
    assert "Currently sold out. Current price £25." in captured["excerpt"]
    assert "14.00" not in captured["excerpt"] and "InStock" not in captured["excerpt"]


def test_current_offer_permitting_single_item_stays_structured():
    url = BASE + "delta"
    offer = {
        "@type": "Offer",
        "price": "14.00",
        "priceCurrency": "GBP",
        "availability": "https://schema.org/InStock",
        "validFrom": "2021-01-01",
        "priceValidUntil": "2099-01-01",
        "eligibleQuantity": {"@type": "QuantitativeValue", "minValue": 1},
    }
    result = checks.extract(url, page("Delta", url, offer))
    assert result["offer"] == {"currency": "GBP", "price": "14.00", "availability": "InStock"}


@pytest.mark.parametrize("variant_id", ["101", "202"])
def test_structured_offer_matches_selected_variant(variant_id):
    url = BASE + "kettle?variant=202"
    schema = {
        "@type": "ProductGroup",
        "url": url,
        "name": "Field kettle 1.1 L",
        "hasVariant": {
            "@type": "Product",
            "url": f"?variant={variant_id}",
            "offers": {
                "@type": "Offer",
                "price": "22",
                "priceCurrency": "GBP",
                "availability": "https://schema.org/InStock",
            },
        },
    }
    snapshot = checks.extract(
        url,
        f'<link rel="canonical" href="{url}"><script type="application/ld+json">'
        + json.dumps(schema)
        + "</script><h1>Field kettle 1.1 L</h1>",
    )
    assert snapshot["status"] == "read" and "Field kettle 1.1 L" in snapshot["excerpt"]
    if variant_id == "202":
        assert snapshot["offer"] == {"currency": "GBP", "price": "22", "availability": "InStock"}
    else:
        assert snapshot["offer"] is None and "GBP 22" not in snapshot["excerpt"]


def test_base_page_checks_variant_and_offer_selectors_together():
    url = BASE + "kettle"
    selected = "?variant=101"
    offer = {"@type": "Offer", "price": "22", "priceCurrency": "GBP", "url": selected}
    schema = {
        "@type": "ProductGroup",
        "url": url,
        "name": "Field kettle",
        "hasVariant": {"@type": "Product", "url": selected, "offers": offer},
    }
    html = '<script type="application/ld+json">{}</script><h1>Field kettle</h1>'
    assert checks.extract(url, html.format(json.dumps(schema)))["offer"]["price"] == "22"
    offer["url"] = "?variant=202"
    assert checks.extract(url, html.format(json.dumps(schema)))["offer"] is None


@pytest.mark.parametrize("item", ["delta", "other"])
def test_offer_explicit_item_matches_page(item):
    url = BASE + "delta"
    offer = {
        "@type": "Offer",
        "price": "22",
        "priceCurrency": "GBP",
        "itemOffered": {"@type": "Product", "url": BASE + item},
    }
    result = checks.extract(url, page("Delta", url, offer))
    assert result["status"] == "read"
    assert (result["offer"] is not None) is (item == "delta")


@pytest.mark.parametrize(
    ("description", "public"),
    [
        ("£22 for Gold members only. £32 for non-members.", False),
        ("Minimum order £50.", False),
        ("Minimum order €50.20.", False),
        ("£22 for subscribers. £32 as a one-off.", False),
        ("£22 for members and non-members.", True),
        ("£22 for a one-off order. No minimum order £50.", True),
        ("£22 for a one-off order. Minimum order £50 for free shipping.", True),
    ],
)
def test_offer_description_preserves_explicit_purchase_terms(description, public):
    url = BASE + "delta"
    offer = {
        "@type": "Offer",
        "price": "22",
        "priceCurrency": "GBP",
        "availability": "https://schema.org/InStock",
        "description": description,
    }
    result = checks.extract(url, page("Delta", url, offer))
    assert f"Offer terms · {description}" in result["excerpt"]
    assert (result["offer"] is not None) is public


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
    pending = inv.reserve(active, action, WEB, model="test")
    for previous in [
        None,
        WEB | {"id": str(uuid4())},
        WEB | {"status": "review"},
        WEB | {"status": "rejected"},
        WEB | {"investigation": pending},
        WEB | {"investigation": pending | {"status": "failed"}},
    ]:
        with pytest.raises(ValueError):
            inv.reserve(active, action, previous, model="test")
    retry = action.model_copy(update={"retry_of": pending["id"]})
    assert (
        inv.reserve(
            active, retry, WEB | {"investigation": pending | {"status": "failed"}}, model="test"
        )["id"]
        != pending["id"]
    )
    with pytest.raises(ValueError):
        inv.reserve(
            active, retry, WEB | {"investigation": pending | {"status": "complete"}}, model="test"
        )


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
    monkeypatch.setattr(provider.public_pages, "fetch", read)
    result = asyncio.run(
        inv.investigate(
            provider.research_ports("test"),
            BRIEF,
            WEB | {"sources": WEB["sources"] + [BASE + str(i) for i in range(3)]},
            {},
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
            provider.research_ports("test"),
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


def completed_web(prompt, name, reason, time):
    url = BASE + name.lower()
    quote = f"| 1 | {name} | {reason} |"
    listing = {
        "id": "S1",
        "status": "read",
        "title": name,
        "excerpt": f"{name}: {reason}",
        "url": url,
        "time": time,
    }
    analysis = inv.validate(
        FACT
        | {
            "first": name,
            "answer_quote": quote,
            "checks": [
                {"source": "S1", "role": "first", "quote": listing["excerpt"], "finding": reason}
            ],
        },
        quote,
        [listing],
    )
    return WEB | {
        "id": name,
        "case": "buyer",
        "prompt": prompt,
        "text": quote,
        "time": time,
        "model": "stub",
        "mention": False,
        "sources": [url],
        "investigation": {
            "id": name + "-investigation",
            "status": "complete",
            "analysis": analysis,
            "pages": [listing],
            "notes": [],
        },
    }


def test_replayed_investigations_keep_table_quotes_and_question_source_labels():
    hiking = completed_web("Which binoculars suit hiking?", "Atlas", "light", "2026-01-01")
    birding = completed_web("Which binoculars suit birding?", "Delta", "compact", "2026-01-02")
    astronomy = completed_web("Which binoculars suit astronomy?", "Orion", "tripod", "2026-01-03")
    study = SimpleNamespace(
        data=SimpleNamespace(brief=BRIEF),
        experiments=[birding, astronomy, hiking],
        indexed=lambda _: {},
        plan={},
    )
    report = generation.summary(study, "buyer", [])
    astronomy_text = "Investigation I1 · Which binoculars suit astronomy?"
    birding_text = "Investigation I2 · Which binoculars suit birding?"
    assert report["answer"].index(astronomy_text) < report["answer"].index(birding_text)
    assert "Investigation I3" not in report["answer"]
    assert "“| 1 | Orion | tripod |”" in report["answer"]
    assert "I1/S1 · tripod" in report["answer"] and "I2/S1 · compact" in report["answer"]
    sources = [s for s in report["sources"] if s["claim"].startswith("Direct read")]
    assert [(s["label"], s["url"]) for s in sources] == [
        ("I1/S1 · Orion", BASE + "orion"),
        ("I2/S1 · Delta", BASE + "delta"),
    ]
    scoped = generation.summary(study, "buyer", [], birding["prompt"])
    assert "“| 1 | Delta | compact |”" in scoped["answer"] and "Orion" not in scoped["answer"]
    assert inv.review(birding)["investigation"]["analysis"]["answer_quote"] == birding["text"]


def test_saved_investigation_preserves_explicit_offline_commands():
    study = SimpleNamespace(
        data=SimpleNamespace(brief=BRIEF, replication=None),
        experiments=[{"investigation": {"status": "complete"}}],
    )
    generate = Question(text="Generate shopper questions to investigate whether pack size matters")
    inspect = Question(text="Show the saved investigation")
    assert routing.route(study, generate, []) == "generate_queries"
    assert routing.route(study, inspect, []) == "inspect_responses"
    assert routing.route(study, inspect, [{"tool": "inspect_responses"}]) is None
    pinned = generate.model_copy(update={"evidence": EvidenceQuestion(slot="p", revision="0" * 64)})
    assert routing.route(study, pinned, []) == "inspect_responses"


def test_merchant_response_report_retains_feedback_and_investigation_sources(monkeypatch):
    study = default_plugin().study
    assert study.merchant
    case = study.data.default_case
    trial = completed_web("Which binoculars suit birding?", "Delta", "compact", "2026-01-02")
    study.experiments = [trial | {"case": case}]
    feedback = {
        "id": "1",
        "label": "Catalogue feedback",
        "claim": "Reviewed catalogue",
        "url": BASE + "catalogue",
    }
    monkeypatch.setattr(
        handlers, "response_report", lambda *_: {"answer": "Reviewed.", "sources": [feedback]}
    )
    tools = handlers.Tools(study, Question(text="Show the saved investigation", case=case), [])
    result = tools.inspect_responses()
    assert result["campaign_evidence"]
    assert result["sources"][0] == feedback
    assert result["sources"][-1]["label"] == "I1/S1 · Delta"
    assert len({source["id"] for source in result["sources"]}) == len(result["sources"])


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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "What does the saved campaign evidence say about retailer recommendations?",
            "inspect_responses",
        ),
        ("Show the saved campaign evidence about retailer recommendations.", "inspect_responses"),
        ("Where can I buy this according to saved campaign evidence?", "discover_sources"),
        ("Who stocks this according to saved campaign evidence?", "discover_sources"),
        ("Which retailers were recommended in the saved campaign evidence?", "inspect_responses"),
        (
            "Which retailers do AI assistants say are in stock in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers did ChatGPT say were in stock in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers did Gemini say were in stock in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers have stock in the Google AI Mode responses saved as campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers do you recommend as in stock according to saved campaign evidence?",
            "discover_sources",
        ),
        (
            "What does the Digital coverage panel say about retailers according to campaign evidence?",
            "discover_sources",
        ),
        (
            "Show the saved shopper responses about stock from campaign evidence.",
            "inspect_responses",
        ),
        (
            "Which retailers were reported out of stock in our digital coverage checks according to campaign evidence?",
            "discover_sources",
        ),
        (
            "Which retailers have stock in the shopper responses we saved as campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers did chatbots previously recommend as in stock in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers were reported out of stock in the seller checks saved as campaign evidence?",
            "discover_sources",
        ),
        (
            "Which retailers do assistants say are in stock in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers have it in stock according to the shopper responses in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers did shoppers say had it in stock in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers were recommended as available by assistants in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "What retailers did shoppers mention as in stock in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers have it in stock according to the saved campaign evidence?",
            "discover_sources",
        ),
        (
            "What retailers did shoppers mention in the saved campaign evidence?",
            "inspect_responses",
        ),
        (
            "Which retailers have the product in stock according to the saved campaign evidence?",
            "discover_sources",
        ),
    ],
)
def test_saved_campaign_evidence_distinguishes_inspection_from_seller_queries(text, expected):
    study = default_plugin().study
    assert routing.route(study, Question(text=text), []) == expected
    pinned = EvidenceQuestion(slot="example", revision="0" * 64)
    assert routing.route(study, Question(text=text, evidence=pinned), []) == "inspect_responses"

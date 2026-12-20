import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from gtm_lab.adapters.models import live, offline
from gtm_lab.adapters.serp import parse_serpapi
from gtm_lab.adapters.sqlite import Conflict, SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility.domain.observation import Capture
from gtm_lab.plugins.ai_visibility.experiments.trial import shopper_pair
from gtm_lab.plugins.ai_visibility.experiments.wording import compare_copy
from gtm_lab.server import create_app
from gtm_lab.workspace.settings import SEED

study = default_plugin().study
PLAN = study.plan


def compare(case):
    return compare_copy(study, case)


coverage = default_plugin().coverage
review = study.review


@pytest.fixture
def harness(tmp_path):
    return Harness(default_plugin(), SQLiteStore(tmp_path / "work.db", seed=SEED), offline)


def ask(h, text, case="B", key=None, model=None):
    return asyncio.run(h.ask(key or str(uuid4()), Question(text=text, case=case), model))


@pytest.mark.parametrize(
    "case,control,candidate",
    [
        ("A", ["Ask", "Ask", "Ask"], "Ask"),
        ("B", ["Unclear", "Fits", "Fits"], "Fits"),
        ("C", ["Unclear", "Unclear", "No fit"], "No fit"),
        ("D", ["Unclear", "Fits", "Fits"], "Fits"),
    ],
)
def test_matched_rules(case, control, candidate):
    rows = compare(case)["rows"]
    assert [x["current"] for x in rows] == control
    assert [x["proposed"] for x in rows] == [candidate] * 3


def test_memory_replay_and_change(harness):
    first = ask(harness, "Test clearer wording", key="one")
    assert first["status"] == "complete"
    assert [e["tool"] for e in first["events"]] == ["check_sources", "test_copy"]
    assert first["requests"] == 3
    second = ask(harness, "Repeat for this shopper", "C")
    assert second["report"]["rows"][0]["proposed"] == "No fit"
    assert second["context"]["operation"] == "one"
    assert ask(harness, "Test clearer wording", key="one") == first
    assert len(harness.store.history()) == 2
    with pytest.raises(Conflict):
        ask(harness, "Compare offers", key="one")


def test_policy_reacts_to_missing_slots(harness):
    assert ask(harness, "Next capture")["report"]["slot"] == "UK-01"
    harness.store.add(review(Capture(**sample())))
    assert ask(harness, "Next capture")["report"]["slot"] == "UK-05"
    assert ask(harness, "Next capture", "C")["report"]["slot"] == "UK-06"


@pytest.mark.parametrize(
    "text,tool",
    [
        ("Show the brief", "read_brief"),
        ("How often do they recommend us?", "inspect_coverage"),
        ("Compare alternatives", "compare_offers"),
        ("Plan a retest", "plan_retest"),
        ("Where is the source?", "check_sources"),
    ],
)
def test_skills(harness, text, tool):
    assert ask(harness, text)["events"][-1]["tool"] == tool


def sample():
    return {
        "slot": "UK-01",
        "prompt": PLAN["UK-01"]["prompt"],
        "text": "Illustration for unit test",
        "observed_at": "2026-10-01T11:00:00Z",
        "setup": "Synthetic test record",
        "review": {"label": "verified", "note": "Test only", "source": "https://example.org/item"},
    }


def test_coverage_and_rejection(harness):
    entry = review(Capture(**sample()))
    assert harness.store.add(entry)
    assert not harness.store.add(entry)
    with pytest.raises(Conflict):
        harness.store.add(dict(entry, text="another response"))
    report = coverage(
        [entry, entry, dict(entry, origin="simulation"), dict(entry, origin="serpapi")]
    )
    assert (report["planned"], report["reviewed"]) == (24, 1)
    assert len(report["rows"]) == 8 and all(r["planned"] == 3 for r in report["rows"])
    assert sum(r["labels"].get("verified", 0) for r in report["rows"]) == 1
    bad = sample()
    bad["review"]["source"] = None
    with pytest.raises(ValueError):
        Capture(**bad)
    with pytest.raises(ValueError):
        review(Capture(**dict(sample(), prompt="changed")))
    with pytest.raises(ValueError):
        review(Capture(**dict(sample(), slot="UK-06", prompt=PLAN["UK-06"]["prompt"])))
    with pytest.raises(ValueError):
        Capture(**dict(sample(), observed_at="2099-01-01T00:00:00Z"))


def test_pending_race_and_immutable_finish(harness):
    def start(_):
        try:
            harness.store.start("pending", {"question": {}})
            return "admitted"
        except Conflict:
            return "blocked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(start, [1, 2])) == ["admitted", "blocked"]
    with pytest.raises(Conflict):
        harness.store.start("pending", {"question": {}})
    harness.store.finish("pending", {"status": "incomplete"})
    with pytest.raises(Conflict):
        harness.store.finish("pending", {})


def test_no_generated_fact_without_tool(harness):
    def respond(messages, info):
        return ModelResponse(parts=[TextPart("Invented claim")])

    result = ask(harness, "why", model=FunctionModel(respond))
    assert result["status"] == "incomplete" and "Invented" not in json.dumps(result)


def test_budget_stops_repetition(harness):
    result = ask(harness, "keep going", model=offline(lambda: "read_brief"))
    assert result["status"] == "incomplete" and len(result["events"]) == 4
    assert "report" not in result


def test_trial_pair_isolated(harness):
    payloads = []

    def shopper(messages, info):
        assert not info.function_tools
        payloads.append(str(messages))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"verdict": "No fit"})])

    ask(harness, "brief analyst-only-marker")
    engine = FunctionModel(shopper)

    def run():
        return asyncio.run(shopper_pair(harness.store, "trial", "C", 0, engine, study=study))

    trial = run()
    assert trial["status"] == "complete" and trial["origin"] == "simulation"
    assert trial == run() and len(payloads) == 2
    assert all("analyst-only-marker" not in m and "Grind" not in m for m in payloads)
    assert "Does not fit" not in payloads[0] and "Does not fit" in payloads[1]
    assert "No fit" not in payloads[1].split("UserPromptPart")[-1].split("timestamp")[0]
    assert coverage(harness.store.captures())["reviewed"] == 0


def test_private_partial_trial_and_redaction(harness):
    calls = []

    def fail(messages, info):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("sensitive-marker")
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"verdict": "Ask"})])

    engine = FunctionModel(fail)
    for _ in range(2):
        r = asyncio.run(shopper_pair(harness.store, "partial", "A", 0, engine, study=study))
        assert r["status"] == "incomplete" and len(r["events"]) == 1
    assert len(calls) == 2 and "sensitive-marker" not in str(harness.store.history())


def test_provider_import_is_separate(tmp_path, harness):
    f = tmp_path / "export.json"
    raw = {
        "search_metadata": {
            "status": "Success",
            "created_at": "2026-10-01 12:00:00 UTC",
            "id": "xyz",
        },
        "search_parameters": {
            "engine": "google_ai_mode",
            "q": "Decaf",
            "api_key": "sensitive-marker",
            "gl": "uk",
        },
        "reconstructed_markdown": "Sample",
        "references": [{"link": "https://example.org/"}],
    }
    f.write_text(json.dumps(raw))
    parsed = parse_serpapi(f)
    assert "sensitive-marker" not in str(parsed)
    assert parsed["sources"] == ["https://example.org/"]
    harness.store.add(parsed)
    assert ask(harness, "Check coverage")["report"]["reviewed"] == 0
    raw["search_parameters"]["engine"] = "google"
    f.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        parse_serpapi(f)


@pytest.mark.parametrize(
    "provider,model", [("openai", "gpt-6.1-terra"), ("openrouter", "openai/gpt-6.1-terra")]
)
def test_model_wiring_without_network(provider, model, monkeypatch):
    monkeypatch.setenv(provider.upper() + "_API_KEY", "test-placeholder")
    assert live(provider).model_name == model


def test_loopback_app(harness):
    client = TestClient(create_app(harness), base_url="http://localhost")
    url = "/api/ask/" + str(uuid4())
    data = {"text": "Test clearer wording"}
    assert client.post(url, json=data).status_code == 403
    client.headers["origin"] = "http://localhost"
    assert client.post(url, json=dict(data, provider="openai")).status_code == 422
    response = client.post(url, json=data)
    assert response.json()["origin"] == "offline"
    assert client.post(url, json=data).json() == response.json()
    assert client.post(url, json={"text": "new"}).status_code == 409
    assert client.post("/api/review", json=sample()).status_code == 200
    assert client.get("/api/workspace").json()["coverage"]["reviewed"] == 1
    assert client.get("/api/workspace", headers={"host": "foreign.example"}).status_code == 400


@pytest.mark.parametrize("route", ["openai", "openrouter"])
def test_native_tool_request_with_mock_transport(harness, monkeypatch, route):
    import httpx
    import openai

    calls = []
    client_class = openai.AsyncOpenAI

    def handle(request):
        body = json.loads(request.content)
        calls.append(body)
        first = len(calls) == 1
        if route == "openai":
            items = (
                [
                    {
                        "id": "fc_mock",
                        "type": "function_call",
                        "call_id": "call_mock",
                        "name": "check_sources",
                        "arguments": "{}",
                        "status": "completed",
                    }
                ]
                if first
                else [
                    {
                        "type": "message",
                        "role": "assistant",
                        "id": "msg_mock",
                        "content": [{"type": "output_text", "text": "done", "annotations": []}],
                        "status": "completed",
                    }
                ]
            )
            items.insert(
                0,
                {
                    "type": "reasoning",
                    "id": "rs_example",
                    "summary": [{"type": "summary_text", "text": "Checking the source."}],
                    "encrypted_content": "private-placeholder",
                },
            )
            return httpx.Response(
                200,
                json={
                    "id": "resp_mock",
                    "created_at": 1775000000,
                    "object": "response",
                    "status": "completed",
                    "model": body["model"],
                    "output": items,
                    "usage": {
                        "input_tokens": 500,
                        "output_tokens": 60,
                        "total_tokens": 560,
                        "input_tokens_details": {"cached_tokens": 100},
                        "output_tokens_details": {"reasoning_tokens": 25},
                    },
                    "parallel_tool_calls": False,
                    "tool_choice": "auto",
                    "tools": [],
                },
            )
        msg = {"role": "assistant", "content": "done"}
        if first:
            msg = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_mock",
                        "type": "function",
                        "function": {"name": "check_sources", "arguments": "{}"},
                    }
                ],
            }
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl_mock",
                "object": "chat.completion",
                "created": 1775000000,
                "model": body["model"],
                "provider": "OpenAI",
                "choices": [
                    {"index": 0, "message": msg, "finish_reason": "tool_calls" if first else "stop"}
                ],
            },
        )

    def local(**kwargs):
        assert kwargs["max_retries"] == 0
        return client_class(
            **kwargs, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle))
        )

    monkeypatch.setattr(openai, "AsyncOpenAI", local)
    monkeypatch.setenv(route.upper() + "_API_KEY", "mock-key")
    result = asyncio.run(
        harness.ask(
            "inspect", Question(text="Verify the sources", case="B"), live(route), route=route
        )
    )
    assert result["status"] == "complete", (result, len(calls))
    assert len(calls) == 2 and result["events"][0]["tool"] == "check_sources"
    names = [t.get("function", t)["name"] for t in calls[0]["tools"]]
    assert len(names) == 39 and set(names) == {
        "resolve_research_scope",
        "discover_sources",
        "verify_coverage",
        "generate_queries",
        "inspect_responses",
        "compare_recommendations",
        "assess_replication",
        "analyse_shopper_occasions",
        "test_product_content",
        "optimise_variant_citations",
        "estimate_commercial_impact",
        "validate_blend_repair",
        "diagnose_storefront",
        "select_experiment",
        "reconcile_recommendations",
        "discover_candidates",
        "compare_candidate_coverage",
        "validate_simulation",
        "simulate_retrieval",
        "interpret_shopper_intent",
        "compare_discoverability",
        "inspect_commerce_protocols",
        "orchestrate_campaign",
        "review_campaign_decision",
        "simulate_interventions",
        "simulate_storefront",
        "inspect_merchant_readiness",
        "compare_competitors",
        "propose_hypotheses",
        "resolve_products",
        "plan_campaign",
        "load_capability",
        "check_sources",
        "compare_offers",
        "inspect_coverage",
        "test_copy",
        "plan_retest",
        "read_brief",
        "next_capture",
    }
    first, second = [json.dumps(packet, ensure_ascii=False) for packet in calls]
    assert "Claim accuracy and brand policy checks" in first
    assert "A source link alone" not in first and "A source link alone" in second
    assert "cheapest eligible product" not in second
    assert [s["id"] for s in result["skills"]] == ["representation_analysis"]
    assert "Ocado" in json.dumps(calls[1])
    if route == "openai":
        assert calls[0]["store"] is False
        assert calls[0]["reasoning"]["summary"] == "auto"
        assert len(result["calls"]) == 2
        first = result["calls"][0]
        assert first["summary"] == "Checking the source."
        assert (first["input"], first["output"], first["cached"], first["reasoning"]) == (
            500,
            60,
            100,
            25,
        )
        assert "private-placeholder" not in json.dumps(result)
    else:
        for packet in calls:
            assert packet["provider"] == {
                "only": ["openai"],
                "allow_fallbacks": False,
                "require_parameters": False,
            }
            assert packet["parallel_tool_calls"] is False
            assert packet["max_tokens"] == 1300


@pytest.mark.parametrize(
    ("status", "metadata", "guidance"),
    [
        (404, {}, "No matching model endpoint"),
        (403, {}, "This account cannot use the selected model"),
        (403, {"limit_source": "openrouter_key_limit"}, "remaining spending limit"),
        (402, {"limit_source": "openrouter_key_limit"}, "remaining spending limit"),
    ],
)
def test_openrouter_rejection_is_actionable_and_private(
    harness, monkeypatch, status, metadata, guidance
):
    import httpx
    import openai

    original = openai.AsyncOpenAI

    def rejected(request):
        return httpx.Response(
            status,
            json={"error": {"code": status, "message": "private-marker", "metadata": metadata}},
        )

    def client(**kwargs):
        return original(
            **kwargs, http_client=httpx.AsyncClient(transport=httpx.MockTransport(rejected))
        )

    monkeypatch.setattr(openai, "AsyncOpenAI", client)
    result = asyncio.run(
        harness.ask(
            "unavailable",
            Question(text="Check the links", case="B"),
            live("openrouter", key="mock-key"),
            route="openrouter",
        )
    )
    assert result["status"] == "incomplete" and not result["events"]
    assert guidance in result["message"]
    assert "private-marker" not in json.dumps(result)

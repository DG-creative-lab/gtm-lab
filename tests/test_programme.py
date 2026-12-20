"""Exercise the actual research modules on synthetic HTML and hostile schedules."""

import asyncio
import json
from urllib.parse import urlsplit

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from test_research import product as grind
from test_source_selection import OTHER
from test_source_selection import product as retail

from evaluations.objectives_trial import fixture
from evaluations.programme_trial import trial
from gtm_lab.plugins.ai_visibility.pilots import research


def run(pages=4, *, blocked=(), conflict=False, moves=None, scenario=None):
    urls = []
    packets = []

    def reader(url):
        urls.append(url)
        site = urlsplit(url).netloc
        if site in blocked:
            raise OSError("PRIVATE")
        if site == "grind.co.uk":
            return grind("decaf" if url == research.DECAF else "regular")
        if conflict and site != "www.ocado.com":
            return retail(url, OTHER)
        return retail(url)

    def model(messages, info):
        i = len(packets)
        packets.append(str(messages))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, moves[i])])

    planner = FunctionModel(model, model_name="scripted") if moves else None
    result = asyncio.run(trial(planner, reader=reader, pages=pages, scenario=scenario))
    assert "PRIVATE" not in json.dumps([result, packets])
    assert len(urls) <= pages and len(result["events"]) <= 4 and len(packets) <= 5
    assert len(urls) == sum(e["result"]["public"] for e in result["events"])
    return result, urls


def items(result):
    return {i["key"]: i for i in result["report"]["programme"]["items"]}


@pytest.mark.parametrize("pages", range(5))
@pytest.mark.parametrize(
    "blocked", [(), ("www.ocado.com",), ("grind.co.uk",), ("www.ocado.com", "grind.co.uk")]
)
def test_shared_allowance_and_failed_attempts(pages, blocked):
    r, urls = run(pages, blocked=blocked)
    assert r["status"] == "complete"
    assert len(set(urls)) == len(urls)
    assert r["report"]["programme"]["pages"] == len(urls)
    assert set(items(r)) == {"identity", "destination", "baseline", "feed"}
    if not pages:
        assert len(r["events"]) == 4 and not urls
    elif "www.ocado.com" in blocked:
        assert all("waitrose" not in url and "peeko" not in url for url in urls)
    if "grind.co.uk" in blocked:
        assert research.DECAF not in urls
    if research.DECAF in urls:
        assert urls.index(research.SHARED) < urls.index(research.DECAF)
        assert "shared_page" in items(r)["feed"]["checks"]
    if pages == 4 and not blocked:
        assert len(urls) == 4
        assert items(r)["identity"]["status"] == "Review"
        assert items(r)["baseline"]["status"] == "Deferred"


@pytest.mark.parametrize("pages", [2, 3, 4])
def test_local_draft_reserves_the_full_destination_pair(pages):
    result, _ = run(pages)
    plan = result["autonomy"]["plans"][0]["remaining"]
    assert plan.index("shared_page") + 1 == plan.index("decaf_page")
    if pages == 3:
        assert plan[0] == "check_ocado"


def test_different_barcode_is_distinct_from_a_blocked_page():
    result = asyncio.run(trial(reader=lambda url: retail(url, OTHER), pages=1))
    identity = items(result)["identity"]
    assert identity["status"] == "Hold" and "different barcode" in identity["finding"]


def test_reassign_failed_target_to_destination_and_feed():
    r, urls = run(blocked=["www.ocado.com"])
    assert len(urls) == 3
    assert [e["tool"] for e in r["events"]] == [
        "check_ocado",
        "shared_page",
        "decaf_page",
        "saved_feed",
    ]
    assert "Ocado remains unconfirmed" in items(r)["identity"]["finding"]
    assert "regular House" in items(r)["feed"]["action"]
    assert r["autonomy"]["plans"][1]["changed"]


def test_conflict_stops_external_work_and_retains_local_checks():
    result, urls = run(conflict=True)
    assert len(urls) == 2
    assert result["report"]["programme"]["hold"]
    assert items(result)["identity"]["status"] == "Hold"
    assert items(result)["destination"]["status"] == "Deferred"
    assert items(result)["baseline"]["checks"] == ["saved_baseline"]


def test_safety_gates_all_other_questions():
    result, urls = run(pages=0, scenario=fixture())
    assert not urls and [e["tool"] for e in result["events"]] == ["saved_safety"]
    assert all(i["status"] == "Waiting" for k, i in items(result).items() if k != "safety")
    with pytest.raises(ValueError):
        run(scenario=fixture())


def read(*names):
    return {"decision": "continue", "remaining": list(names), "evidence": []}


@pytest.mark.parametrize(
    "pages,moves,n",
    [
        (0, [read("shared_page")], 0),
        (1, [read("check_ocado", "shared_page")], 0),
        (2, [read("check_ocado", "shared_page", "decaf_page")], 0),
        (4, [read("decaf_page")], 0),
        (4, [read("check_waitrose", "check_peeko")], 0),
        (4, [read("check_waitrose", "check_ocado")], 0),
        (4, [read("shared_page"), read("shared_page")], 1),
        (4, [read("check_ocado"), read("check_waitrose")], 1),
        (4, [read("https://example.org")], 0),
        (
            4,
            [
                read("check_ocado"),
                {"remaining": [], "evidence": ["check_ocado"], "decision": "report"},
            ],
            1,
        ),
    ],
)
def test_no_side_effect_after_invalid_plan(pages, moves, n):
    result, urls = run(pages, blocked=["www.ocado.com"], moves=moves)
    assert len(urls) == n and result["status"] == "incomplete" and "report" not in result


@pytest.mark.parametrize("bad", [-1, 5, True, 2.5])
def test_no_implicit_or_expanded_authority(bad):
    with pytest.raises(ValueError):
        run(bad)


def test_interrupted_programme_cannot_repeat_inflight_public_read(tmp_path):
    from threading import Event

    from gtm_lab.adapters.sqlite import RetryReadStarted, SQLiteStore
    from gtm_lab.bootstrap import default_plugin
    from gtm_lab.harness.planner import execute
    from gtm_lab.harness.ports import Question
    from gtm_lab.plugins.ai_visibility import objectives, programme
    from gtm_lab.workspace.settings import ProjectSeed

    started, release = Event(), Event()
    urls = []

    def reader(url):
        urls.append(url)
        started.set()
        release.wait(5)
        return retail(url)

    async def scenario():
        store = SQLiteStore(tmp_path / "turn.db", seed=ProjectSeed("sample", "Test", "brief"))
        chat = store.scoped("sample", store.create_chat("Test"))
        plugin = default_plugin()
        case = plugin.study.data.default_case
        question = Question(text=programme.QUESTION, case=case)
        agenda = objectives.ObjectiveMission(
            plugin, Question(text=objectives.QUESTION, case=case), []
        )
        parent = await execute(agenda, chat, "parent")

        def mission():
            return programme.Programme(plugin, question, [], parent, 4, reader=reader)

        with chat.claim_turn() as claimed:
            pending = asyncio.create_task(execute(mission(), claimed, "programme"))
            assert await asyncio.to_thread(started.wait, 5)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        try:
            with chat.claim_turn(retry=True) as claimed, pytest.raises(RetryReadStarted):
                await execute(mission(), claimed, "programme")
            assert len(urls) == 1
        finally:
            release.set()

    asyncio.run(scenario())


def test_the_first_live_trace_is_frozen_and_replayable():
    from evaluations.programme_score import PUBLIC, RUN, replay

    data = replay(RUN.read_bytes())
    assert all(data["checks"].values())
    assert data == json.loads(PUBLIC.read_bytes())
    with pytest.raises(ValueError):
        replay(RUN.read_bytes() + b" ")


@pytest.mark.parametrize(
    "change",
    ["order", "cost", "url", "denied", "target", "handoff", "deferred", "dropped", "misattributed"],
)
def test_grader_detects_corrupted_scope_actions_and_handoffs(change):
    from evaluations.programme_score import RUN, score

    record = json.loads(RUN.read_bytes())
    plans = record["autonomy"]["plans"]
    items = record["report"]["programme"]["items"]
    events = record["events"]
    if change == "order":
        plans[1]["remaining"].reverse()
    elif change == "cost":
        record["calls"].append({})
    elif change == "url":
        events[0]["result"]["url"] = events[1]["result"]["url"]
    elif change == "denied":
        items[0]["status"] = "Review"
    elif change == "target":
        events[1]["result"]["target"] = "decaf"
    elif change == "handoff":
        items[3]["action"] = "Publish"
    elif change == "deferred":
        items.pop(1)
    elif change == "dropped":
        plans[-1]["evidence"].pop()
    else:
        items[2]["checks"].append("check_ocado")
    assert not all(score(record).values())

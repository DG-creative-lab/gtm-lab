"""Controlled retail pages and bounded planner moves. No live credentials or traffic."""

import asyncio
import json
from urllib.error import HTTPError

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.selection_trial import trial
from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility.pilots import source_selection as selection

GTIN = "5060574950212"
OTHER = "8002200141820"
ALTERNATIVE = "https://www.ocado.com/products/grind-house-decaf-pods/1234"
NAME = "Grind House Decaf 10 coffee pods"


def product(url, barcode=GTIN, name=NAME):
    item = {"@type": "Product", "url": url, "name": name, "gtin13": barcode}
    return f'<h1>{name}</h1><script type="application/ld+json">{json.dumps(item)}</script>PRIVATE'


def register(keep):
    p = default_plugin()
    board = p.study.board
    p.study.board = board.model_copy(
        update={"pages": [row for row in board.pages if row.label in keep]}
    )
    return p


def run(pages, *, plugin=None, moves=None):
    urls = []
    packets = []

    def reader(url):
        urls.append(url)
        item = pages[len(urls) - 1]
        if item == "blocked":
            raise HTTPError(url, 429, "PRIVATE", {}, None)
        return product(url) if item == "match" else product(url, OTHER) if item == "other" else item

    def respond(messages, info):
        move = moves[len(packets)]
        packets.append(str(messages))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, move)])

    model = FunctionModel(respond, model_name="scripted") if moves else None
    result = asyncio.run(trial(model, reader=reader, plugin=plugin))
    assert "PRIVATE" not in json.dumps([result, packets])
    assert len(urls) == len(result["events"]) <= 4
    return result, urls, packets


@pytest.mark.parametrize(
    "pages,expected",
    [
        (["match", "match"], "corroborated"),
        (["match", "blocked", "match"], "corroborated"),
        (["blocked", "match", "other"], "partial"),
        (["blocked"] * 3, "unknown"),
        (["match", "other"], "reconcile"),
        (["other"], "reconcile"),
    ],
)
def test_yield_and_stopping(pages, expected):
    result, urls, _ = run(pages)
    assert result["report"]["decision"] == expected
    assert len(urls) == len(pages)
    assert {selection.retailer(url) for url in urls} == set(
        ["Peeko", "Waitrose", "Ocado"][: len(urls)]
    )
    assert result["skills"][0]["id"] == "source_selection"
    assert not result["calls"]


def test_directory_expands_only_the_current_investigation():
    p = register(["Waitrose"])
    stamp = p.study.board.stamp
    index = "<title>Grind</title>" + "".join(
        f'<a href="{url}">PRIVATE</a>'
        for url in [
            ALTERNATIVE,
            ALTERNATIVE,
            "https://example.com/products/grind-decaf-pods",
            "https://www.ocado.com/cart",
            "https://grind.co.uk/products/decaf-pods",
        ]
    )
    result, urls, _ = run(["match", index, "match"], plugin=p)
    assert urls[1:] == [selection.DIRECTORY, ALTERNATIVE]
    assert result["events"][1]["result"]["added"] == {"check_ocado": ALTERNATIVE}
    assert result["events"][1]["result"]["gap"] == 1
    assert result["autonomy"]["plans"][2]["changed"]
    assert result["report"]["decision"] == "corroborated"
    assert stamp == p.study.board.stamp


@pytest.mark.parametrize(
    "value,state",
    [
        (lambda: product(ALTERNATIVE, name="Grind Dark Decaf 10 pods"), "conflict"),
        (lambda: product(ALTERNATIVE, name="Grind House Decaf 30 coffee pods"), "conflict"),
        (lambda: product(ALTERNATIVE, name="Other brand Decaf Pods"), "unverified"),
        (lambda: product(ALTERNATIVE + "0"), "unverified"),
        (lambda: product(ALTERNATIVE, OTHER), "different"),
        (lambda: product(ALTERNATIVE) + product(ALTERNATIVE, OTHER), "conflict"),
        (lambda: product(ALTERNATIVE, "05060574950212"), "verified"),
        (lambda: product(ALTERNATIVE, "5060574950213"), "blocked"),
        (lambda: f"<title>{NAME}</title>{GTIN}", "unverified"),
        (lambda: "<title>Access denied</title>" + product(ALTERNATIVE), "blocked"),
    ],
)
def test_identity_must_bind_to_requested_product(value, state):
    result = selection.inspect(ALTERNATIVE, GTIN, False, lambda _: value())
    assert result["state"] == state


def test_missing_or_conflicting_reference_prevents_reads():
    assert not selection.reference(register([]).study)
    p = register(["Waitrose", "Peeko"])
    f = p.study.board.pages[0].finding
    f.variants[0] = f.variants[0].model_copy(update={"gtin": OTHER})
    with pytest.raises(ValueError):
        run([], plugin=p)


def read(*ids):
    return {"decision": "continue", "remaining": list(ids), "evidence": []}


def end(code, *ids):
    return {"decision": code, "remaining": [], "evidence": list(ids)}


def test_model_can_choose_new_tool_only_after_discovery():
    index = f'<title>Grind</title><a href="{ALTERNATIVE}">PRIVATE</a>'
    result, urls, packets = run(
        [index, "match", "match"],
        plugin=register(["Waitrose"]),
        moves=[
            read("directory"),
            read("check_ocado", "check_waitrose"),
            read("check_waitrose"),
            end("corroborated", "directory", "check_ocado", "check_waitrose"),
        ],
    )
    assert ALTERNATIVE not in packets[0] and ALTERNATIVE in packets[1]
    assert urls[1] == ALTERNATIVE
    assert result["status"] == "complete"


@pytest.mark.parametrize(
    "pages,moves",
    [
        ([], [read("https://www.ocado.com/cart")]),
        ([], [read("check_waitrose_2")]),
        (["blocked"], [read("check_waitrose"), read("check_waitrose")]),
        (["match"], [read("check_waitrose"), end("partial", "check_waitrose")]),
        (["other"], [read("check_waitrose"), read("check_peeko")]),
        (["match", "match"], [read("check_peeko"), read("check_waitrose"), read("directory")]),
        (
            ["match", "other"],
            [read("check_peeko"), read("check_waitrose"), end("reconcile", "check_waitrose")],
        ),
        (
            ["match", "other"],
            [
                read("check_peeko"),
                read("check_waitrose"),
                end("corroborated", "check_waitrose", "check_peeko"),
            ],
        ),
    ],
)
def test_reject_unsupported_action_or_handoff(pages, moves):
    result, urls, _ = run(pages, moves=moves)
    assert result["status"] == "incomplete" and "report" not in result
    assert len(urls) == len(pages)


def test_only_sealed_run_and_offline_controls_reproduce():
    from evaluations.selection_score import PUBLIC, RUN, controls, replay

    raw = RUN.read_bytes()
    data = replay(raw)
    data["controls"] = asyncio.run(controls())
    assert all(data["checks"].values()) and len(data["controls"]) == 5
    assert all(r["passed"] for r in data["controls"])
    assert json.loads(PUBLIC.read_bytes()) == data
    with pytest.raises(ValueError):
        replay(raw + b" ")


@pytest.mark.parametrize(
    "field", ["host", "decision", "count", "plan", "site", "citation", "time", "barcode", "calls"]
)
def test_grade_detects_altered_evidence(field):
    from evaluations.selection_score import RUN, score

    run = json.loads(RUN.read_bytes())
    row = run["events"][1]["result"]
    plans = run["autonomy"]["plans"]
    if field == "host":
        row["url"] = "https://other.example/"
    elif field == "decision":
        run["report"]["decision"] = "unknown"
    elif field == "count":
        row["gap"] = 1
    elif field == "plan":
        plans[1]["remaining"][0] = "directory"
    elif field == "site":
        row["site"] = "Waitrose"
    elif field == "citation":
        plans[-1]["evidence"].pop()
    elif field == "time":
        row["at"] = "2020-01-01T01:00:00Z"
    elif field == "barcode":
        row["answer"] = row["answer"].replace(GTIN, OTHER)
    else:
        run["calls"] *= 2
    assert not all(score(run).values())


@pytest.mark.parametrize("site", ["Waitrose", "Peeko"])
def test_primary_retail_record_is_bound_to_the_listing(site):
    url = register([site]).study.board.pages[0].url
    item = url.rsplit("/", 1)[-1]

    def record(id, barcode):
        if site == "Waitrose":
            payload = {
                "props": {
                    "pageProps": {"product": {"id": id, "brand": "Grind", "barCodes": [barcode]}}
                }
            }
            return '<script id="__NEXT_DATA__">' + json.dumps(payload) + "</script>"
        payload = {"handle": id, "variants": [{"barcode": barcode}]}
        return (
            "<script>Shopify.current_product = Object.assign({}, "
            + json.dumps(payload)
            + ")</script>"
        )

    def state(data):
        return selection.inspect(url, GTIN, True, lambda _: "<h1>" + NAME + "</h1>" + data)["state"]

    assert state(record(item, GTIN)) == "verified"
    assert state(record(item + "-other", GTIN)) == "unverified"
    assert state(record(item, GTIN) + record(item, OTHER)) == "conflict"


@pytest.mark.parametrize("prefix", [[], ["blocked"]])
def test_alternate_path_on_same_site_does_not_buy_another_attempt(prefix):
    index = f'<title>Grind</title><a href="{ALTERNATIVE}">other</a>'
    plan = [read("directory")]
    if prefix:
        plan += [read("check_ocado"), read("check_ocado_2")]
    else:
        plan += [read("check_ocado", "check_ocado_2")]
    result, urls, _ = run([index, *prefix], moves=plan)
    assert result["status"] == "incomplete" and len(urls) == 1 + len(prefix)


def test_four_read_limit_including_directory_and_no_imputed_match():
    index = "<title>Grind directory</title>"
    result, urls, _ = run(
        [index, "blocked", "blocked", "match"],
        moves=[
            read("directory"),
            read("check_waitrose"),
            read("check_peeko"),
            read("check_ocado"),
            end("partial", "directory", "check_waitrose", "check_peeko", "check_ocado"),
        ],
    )
    assert len(urls) == 4 and len(result["calls"]) == 5
    assert result["report"]["decision"] == "partial"
    assert result["events"][-1]["result"]["matched"] == ["Ocado"]


@pytest.mark.parametrize(
    "name",
    [
        "Grind House Decaf 2 boxes of 10 pods",
        "Grind House Decaf 10 pods pack of 2",
        "Grind House Decaf 10 pods pack of two",
        "Grind House Decaf pods box of twenty",
        "Grind House Decaf pods pack of twelve",
        "Grind House Decaf pods box of 20",
        "Grind House Decaf 2 × 10 pods",
        "Grind House Decaf Two 10-pod boxes",
        "Grind House Decaf 20 eco pods",
        "Grind House Decaf twenty pods",
        "Grind House non-decaf 10 pods",
        "Grind House Decaf caffeinated 10 pods",
    ],
)
def test_contradictory_barcode_never_corroborates(name):
    result = asyncio.run(trial(reader=lambda url: product(url, name=name)))
    assert result["report"]["decision"] == "reconcile"
    assert result["events"][0]["result"]["state"] == "conflict"


@pytest.mark.parametrize(
    "name",
    [
        "Grind House Decaf 10 eco pods",
        "Grind House Decaf pods pack of ten",
        "Grind House Decaf pods box of ten",
        "Grind House Decaf ten pods",
        "Grind House Decaf 1 × 10 pods",
        "Grind House Decaf 10 pods not caffeinated",
    ],
)
def test_matching_barcode_with_compatible_wording(name):
    result = asyncio.run(trial(reader=lambda url: product(url, name=name)))
    assert result["report"]["decision"] == "corroborated"


def test_interrupted_selection_accounts_for_inflight_read(tmp_path):
    from threading import Event

    from gtm_lab.adapters.sqlite import RetryReadStarted, SQLiteStore
    from gtm_lab.harness.planner import execute
    from gtm_lab.harness.ports import Question
    from gtm_lab.workspace.settings import ProjectSeed

    started, release = Event(), Event()
    calls = []

    def reader(url):
        calls.append(url)
        started.set()
        release.wait(5)
        return product(url)

    async def scenario():
        store = SQLiteStore(tmp_path / "turn.db", seed=ProjectSeed("sample", "Test", "brief"))
        chat = store.scoped("sample", store.create_chat("Test"))
        mission = lambda: selection.SourceSelection(
            default_plugin(), Question(text=selection.QUESTION), reader=reader
        )
        with chat.claim_turn() as claimed:
            pending = asyncio.create_task(execute(mission(), claimed, "inflight"))
            assert await asyncio.to_thread(started.wait, 5)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        try:
            with chat.claim_turn(retry=True) as claimed, pytest.raises(RetryReadStarted):
                await execute(mission(), claimed, "inflight")
            assert len(calls) == 1
        finally:
            release.set()

    asyncio.run(scenario())

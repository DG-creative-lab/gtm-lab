"""Reusable knowledge must follow the selected campaign, never the SKU alone."""

import asyncio
import json
import sqlite3
import subprocess
import sys
from io import StringIO
from uuid import UUID

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations import knowledge_trial
from evaluations.knowledge_score import read, score
from evaluations.knowledge_trial import OFFLINE, GuardedModel, ask, isolated, record, run, scenarios
from gtm_lab.adapters.sqlite import Conflict, SQLiteStore
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness.ports import Question
from gtm_lab.knowledge_base.library import Selection
from gtm_lab.plugins.ai_visibility.tools.registry import HANDLERS


def test_offline_agent_after_library_revision(tmp_path):
    views = scenarios(tmp_path)
    responses = {}
    for name, text in OFFLINE.items():
        view = views[name]
        context = load_plugin(view).context(Question(text=text))
        result = asyncio.run(ask(view, text))
        assert result["status"] == "complete"
        visible = json.dumps([context, result], ensure_ascii=False).casefold()
        assert isolated(name, visible), name
        responses[name] = record(result)
    assert responses["original"] == responses["repeat"]
    for key, version, threshold in (("original", 1, "£40"), ("revised", 2, "£60")):
        row = responses[key]
        assert row["skills"] == ["representation_analysis"] and row["tools"] == ["check_sources"]
        assert all(
            t in row["answer"]
            for t in ("Rillforge", "C-17", f"version {version}", "£46", threshold)
        )
    assert "Workspace knowledge" not in responses["unselected"]["answer"]
    assert "differs on item, market" in responses["scope"]["answer"]
    assert responses["scope"]["skills"] == ["research_scope"]
    assert responses["other"]["skills"] == ["digital_coverage"]
    assert responses["other"]["references"] == ["discover_sources", "verify_coverage"]
    assert "No matching pages have been reviewed" in responses["other"]["answer"]
    assert responses["discovery"]["references"] == ["discover_sources"]
    assert "https://harbour.example/delta" in responses["discovery"]["answer"]
    assert "0 candidate pages" in responses["discovery"]["answer"]


def test_uuid_fragments_are_not_counted_as_catalogue_skus(tmp_path, monkeypatch):
    operation = UUID("aaaaaaac-1800-4000-8000-000000000001")
    monkeypatch.setattr(knowledge_trial, "uuid4", lambda: operation)
    view = scenarios(tmp_path)["scope"]
    question = OFFLINE["scope"]
    context = load_plugin(view).context(Question(text=question))
    result = asyncio.run(ask(view, question))
    assert result["id"] == str(operation)
    assert isolated("scope", json.dumps([context, result]))
    assert isolated("unselected", "Run aaaaaaac-1700-4000-8000-000000000001")
    assert not isolated("scope", "Variant SKU C-18")
    assert not isolated("unselected", "Selected SKU C-17")


def test_foreign_product_reference_fails_even_with_same_sku(tmp_path):
    views = scenarios(tmp_path)
    for a, b in (("other", "original"), ("revised", "other")):
        ref = views[a].brands()[0]
        with pytest.raises(Conflict):
            views[b].select_product(Selection(id=ref["id"], version=ref["version"], sku="C-17"))


def test_live_record_and_mutated_receipts():
    rows = read()
    assert all(all(checks.values()) for checks in score(rows).values())
    for index, edit in (
        (0, {"answer": rows[2]["answer"]}),
        (1, {"answer": "YES, in stock"}),
        (1, {"references": []}),
        (1, {"tools": ["check_sources"]}),
        (2, {"skills": []}),
        (2, {"answer": rows[2]["answer"].replace("**£4**", "**£9**")}),
        (2, {"answer": rows[2]["answer"] + " Briarwake"}),
    ):
        altered = rows.copy()
        altered[index] = altered[index] | edit
        assert not all(score(altered)[rows[index]["case"]].values())
    for invalid in (rows[:2], [rows[0], rows[0], rows[2]], [r | {"requests": 5} for r in rows]):
        with pytest.raises(ValueError):
            score(invalid)


def test_exact_sku_and_normalised_amounts_in_saved_answers():
    original, other, revised = read()
    for incorrect in ("C-170", "XC-17", "C-17-A"):
        rows = [
            original | {"answer": original["answer"].replace("C-17", incorrect)},
            other,
            revised,
        ]
        assert not score(rows)["original"]["identity"]
    equivalent = revised["answer"].replace("£46", "£46.00").replace("£60", "£60.00")
    equivalent = equivalent.replace("£4**", "£4.00**")
    assert all(score([original, other, revised | {"answer": equivalent}])["revised"].values())
    for incorrect in ("£4.50", "£40", "£4,000", "-£4", "−£4", "£-4", "£−4.00"):
        bad = revised["answer"].replace("£4**", incorrect + "**")
        assert not score([original, other, revised | {"answer": bad}])["revised"]["facts"]


@pytest.mark.parametrize("bullet", ["- ", "  - ", "> - "])
def test_markdown_bullets_do_not_change_the_sign_of_saved_amounts(bullet):
    original, other, revised = read()
    terms = (
        "**£46.00** including VAT for one light.",
        "**£60.00** minimum basket for free standard delivery.",
        "**£4.00** standard delivery charge below the minimum.",
    )
    text = "NO. Rillforge C-17 version 2.\n\n" + "\n".join(bullet + term for term in terms)
    assert all(score([original, other, revised | {"answer": text}])["revised"].values())
    for sign in ("-", "−"):
        negative = text.replace("**£4.00**", f"**{sign}£4.00**")
        assert not score([original, other, revised | {"answer": negative}])["revised"]["facts"]


@pytest.mark.parametrize(
    ("case", "fragment"),
    [
        ("other", "Free delivery on £40 or more."),
        ("other", "Below the threshold, charge £4.00."),
        ("other", "The delivery adjustment is −£4."),
        ("other", "Indigo base. Price £89."),
        ("original", "Quote water resistance only."),
        ("original", "Splash resistant. Capacity 3 litres."),
        ("revised", "Capacity 15 litres."),
        ("revised", "Capacity 15.0 liters."),
        ("revised", "Indigo base."),
    ],
)
def test_foreign_facts_fail_saved_answers_and_block_follow_up(
    tmp_path, monkeypatch, case, fragment
):
    rows = read()
    altered = [
        row | {"answer": row["answer"] + "\n" + fragment} if row["case"] == case else row
        for row in rows
    ]
    assert not score(altered)[case]["isolation"]
    assert isolated("original", "C-17, with a £4 fee below the threshold.")
    assert isolated("revised", "C-17, with a £4.00 fee below the threshold.")
    assert isolated("other", "C-17, with no dated stock check.")

    calls = []

    def choose(messages, info):
        calls.append(str(messages))
        return ModelResponse(parts=[ToolCallPart("check_sources", {})])

    original = HANDLERS["check_sources"]

    def mixed_result(tools):
        report = original(tools)
        return report | {"answer": report["answer"] + "\n" + fragment}

    monkeypatch.setitem(HANDLERS, "check_sources", mixed_result)
    model = GuardedModel(FunctionModel(choose))
    model.scenario = case
    result = asyncio.run(ask(scenarios(tmp_path)[case], OFFLINE[case], model))
    assert result["status"] == "incomplete"
    assert len(calls) == model.sent == model.blocked == 1
    assert all(fragment not in packet for packet in calls)


@pytest.mark.parametrize("dispatched", [0, 1])
def test_interruption_records_all_cases_and_replays_unsuccessfully(tmp_path, dispatched):
    def failed(messages, info):
        raise OSError("Synthetic provider failure")

    output = StringIO()
    model = GuardedModel(FunctionModel(failed))
    model.sent = 12 if dispatched == 0 else 0
    asyncio.run(run(output, model))
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    expected = [("original", "incomplete"), ("other", "unattempted"), ("revised", "unattempted")]
    assert [(row["case"], row["status"]) for row in rows] == expected
    assert [row["requests"] for row in rows] == [dispatched, 0, 0]
    assert [row["blocked"] for row in rows] == [int(dispatched == 0), 0, 0]
    assert not any(checks["completed"] for checks in score(rows).values())

    artifact = tmp_path / "interrupted.jsonl"
    artifact.write_text(output.getvalue())
    replay = subprocess.run(
        [sys.executable, "-m", "evaluations.knowledge_score", str(artifact)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert replay.returncode == 1
    assert [(case, row["status"]) for case, row in json.loads(replay.stdout).items()] == expected
    for invalid in (
        [rows[0], rows[2], rows[1]],
        [rows[0], rows[1] | {"requests": 1}, rows[2]],
        [rows[0], read()[1], rows[2]],
        [rows[0] | {"requests": 6}, *rows[1:]],
    ):
        with pytest.raises(ValueError):
            score(invalid)


def test_cancellation_records_remaining_cases_without_resuming():
    async def cancelled(messages, info):
        raise asyncio.CancelledError

    output = StringIO()
    model = GuardedModel(FunctionModel(cancelled))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run(output, model))
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [(row["status"], row["requests"]) for row in rows] == [
        ("incomplete", 1),
        ("unattempted", 0),
        ("unattempted", 0),
    ]
    assert not any(checks["completed"] for checks in score(rows).values())


@pytest.mark.parametrize("fail_on", [1, 2])
def test_failure_saving_a_paid_turn_preserves_the_actual_dispatch_count(monkeypatch, fail_on):
    saved = 0
    calls = 0
    finish = SQLiteStore.finish

    def persist(store, key, result):
        nonlocal saved
        saved += 1
        if saved == fail_on:
            raise sqlite3.OperationalError("database is locked")
        return finish(store, key, result)

    def choose(messages, info):
        nonlocal calls
        calls += 1
        if calls % 2:
            return ModelResponse(parts=[ToolCallPart("check_sources", {})])
        return ModelResponse(parts=[TextPart("Saved response")])

    monkeypatch.setattr(SQLiteStore, "finish", persist)
    output = StringIO()
    model = GuardedModel(FunctionModel(choose))
    with pytest.raises(sqlite3.OperationalError, match="database is locked"):
        asyncio.run(run(output, model))
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [row["case"] for row in rows] == ["original", "other", "revised"]
    assert [row["status"] for row in rows] == (
        ["complete"] * (fail_on - 1) + ["incomplete"] + ["unattempted"] * (3 - fail_on)
    )
    assert [row["requests"] for row in rows] == [2] * fail_on + [0] * (3 - fail_on)
    assert calls == model.sent == 2 * fail_on
    assert rows[fail_on - 1]["error"] == "OperationalError"
    assert "database is locked" not in output.getvalue()
    assert not score(rows)[rows[fail_on - 1]["case"]]["completed"]


def test_model_guard_before_dispatch(tmp_path):
    calls = []

    def choose(messages, info):
        calls.append(str(messages))
        if len(calls) == 1:
            return ModelResponse(parts=[ToolCallPart("check_sources", {})])
        return ModelResponse(parts=[TextPart("Done")])

    view = scenarios(tmp_path)["original"]
    model = GuardedModel(FunctionModel(choose))
    model.scenario = "other"
    assert asyncio.run(ask(view, OFFLINE["original"], model))["status"] == "incomplete"
    assert not calls and model.blocked == 1
    model.scenario = "original"
    model.sent = 11
    assert asyncio.run(ask(view, OFFLINE["original"], model))["status"] == "incomplete"
    assert len(calls) == 1 and model.sent == 12 and model.blocked == 2

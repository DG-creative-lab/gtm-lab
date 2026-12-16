"""The reminder is the only prompt change. Fresh cases cannot see the answer key."""

import asyncio
import json
from collections import Counter
from copy import deepcopy

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.feedback import CASES, blind, run
from evaluations.feedback_report import answer_id, summarise


@pytest.fixture
def rehearsal(tmp_path):
    packets = []

    def answer(messages, info):
        if len(messages) == 1:
            packets.append(json.loads(messages[0].parts[0].content))
            return ModelResponse(parts=[ToolCallPart("check_sources", {})])
        return ModelResponse(parts=[TextPart("UNKNOWN")])

    report = asyncio.run(run(FunctionModel(answer), tmp_path / "practice.json"))
    return report, packets


def test_controlled_arms_and_masking(rehearsal):
    report, packets = rehearsal
    assert len(packets) == 16
    assert report["specHash"] == "bcf5eefd9917e01567dac185ef7fa91dbf3621db06e414c319339be339e02d54"
    orders = Counter()
    for i, (case, pair) in enumerate(zip(CASES, report["pairs"], strict=True)):
        orders[case.lesson, pair[0]["enabled"]] += 1
        first, second = packets[i * 2 : i * 2 + 2]
        for turn, arm in zip((first, second), pair, strict=True):
            assert turn.pop("reviewer_method_reminders", []) == (
                [report["cases"][i]["method"]] if arm["enabled"] else []
            )
            assert turn["recent_turns"] == [] and turn["previous"] is None
            assert case.criterion not in str(turn)
            assert "Omitted training text" not in str(turn)
        assert first == second
        assert pair[0]["revision"] == pair[1]["revision"]
    assert len(orders) == 8 and max(orders.values()) == 1
    hidden = blind(report)
    for case in hidden:
        assert set(case) == {"title", "criterion", "answers"}
        assert all(set(x) == {"id", "text"} for x in case["answers"])


def test_incomplete_or_contaminated_comparisons_never_score(rehearsal):
    report, _ = rehearsal
    grades = {answer_id("UNKNOWN"): {"pass": True, "note": "example"}}
    for field, invalid in [
        ("status", "incomplete"),
        ("revision", "other"),
        ("enabled", True),
        ("reminders", ["cause"]),
        ("calls", []),
    ]:
        edited = deepcopy(report)
        edited["pairs"][0][0][field] = invalid
        with pytest.raises(ValueError):
            summarise(edited, grades)
    report["cases"][0]["expected"] = "NORTH"
    with pytest.raises(ValueError):
        summarise(report, grades)


def test_report_and_proposal_match_the_frozen_experiment():
    from hashlib import sha256
    from pathlib import Path

    from evaluations.feedback_report import candidates

    raw = (Path(__file__).resolve().parents[1] / "frontend/public/terra-feedback.json").read_bytes()
    assert (
        sha256(raw).hexdigest()
        == "669012a9369a2742ec1edb6c6ba6274507cd2b997670be773b5832854f3a1580"
    )
    data = json.loads(raw)
    rows = data["rows"]
    assert len(rows) == 8 and data["synthetic"]
    for row, case in zip(rows, CASES, strict=True):
        assert row["criterion"] == case.criterion and row["record"] == case.record
        assert row["baseline"]["reminders"] == [] and row["lesson"]["reminders"] == [case.lesson]
        assert row["baseline"]["revision"] == row["lesson"]["revision"]
        for arm in ("baseline", "lesson"):
            assert row[arm]["answer"].splitlines()[0] == case.expected
            assert "check_sources" in row[arm]["tools"]
    for arm in ("baseline", "lesson"):
        totals = data["results"][arm]
        calls = [c for r in rows for c in r[arm]["calls"]]
        assert len(calls) == totals["calls"] == 24
        for metric in ("input", "cached", "output"):
            assert sum(c[metric] for c in calls) == totals[metric]
        assert not any("summary" in c for c in calls)
        assert max(c["input"] for c in calls) == totals["peak"]
        assert sum(r[arm]["calls"][0]["input"] for r in rows) == totals["first"]
        assert sum(r[arm]["rationale"] for r in rows) == totals["reasons"]
    assert data["candidates"] == candidates(rows)
    assert len(data["candidates"]) == 1
    assert data["candidates"][0]["status"] == "proposal"
    assert data["candidates"][0]["inputDelta"] == 2907
    assert not candidates(rows[1:])
    rows[0]["lesson"]["decision"] = False
    assert not candidates(rows)

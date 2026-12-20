"""Inspect model-visible inputs as well as the final skill trace."""

import asyncio
import json
from io import StringIO

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.skill_comparison import compare
from gtm_lab.plugins.ai_visibility.catalogue import SHARED_TOOLS
from gtm_lab.plugins.ai_visibility.tools import handlers, registry


def test_registered_boundaries():
    assert registry.Tools is handlers.Tools
    assert len(registry.HANDLERS) == 38
    assert all(
        method is getattr(handlers.Tools, name) for name, method in registry.HANDLERS.items()
    )
    assert "__init__" not in registry.HANDLERS


def test_same_evidence_with_and_without_guidance():
    packets = []

    def choose(messages, info):
        tools = {tool.name: tool.description for tool in info.function_tools}
        packets.append((str(messages), tools))
        if len(packets) % 2:
            return ModelResponse(parts=[ToolCallPart("verify_coverage", {})])
        return ModelResponse(parts=[TextPart("End of scripted run")])

    saved = StringIO()
    asyncio.run(compare(saved, FunctionModel(choose)))
    rows = [json.loads(s) for s in saved.getvalue().splitlines()]
    assert [(r["case"], r["arm"]) for r in rows] == [
        ("original", "on"),
        ("original", "off"),
        ("other", "off"),
        ("other", "on"),
        ("revised", "on"),
        ("revised", "off"),
    ]
    assert len(packets) == 12
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        assert a["inputs"] == b["inputs"] and a["observations"] == b["observations"]
    for i, row in enumerate(rows):
        on = row["arm"] == "on"
        assert row["requests"] == 2 and row["blocked"] == 0
        assert row["skills"] == (["digital_coverage"] if on else [])
        assert row["references"] == (["verify_coverage"] if on else [])
        for step, (text, tools) in enumerate(packets[2 * i : 2 * i + 2]):
            assert ("load_capability" in tools) == on
            assert set(tools) - {"load_capability"} == SHARED_TOOLS
            assert ("Loads digital_coverage" in tools["verify_coverage"]) == on
            assert ("A price on a sold-out page" in text) == (on and step == 1)
            assert ("Treat client-approved sources as leads" in text) == (on and step == 1)
            assert "Add spelling variants" not in text
            assert "Always use a relevant evidence tool" in text
            assert "Apply relevant brand constraints" in text
            if not on:
                assert "load_capability" not in text and "digital_coverage" not in text
            if step == 0:
                assert "End of scripted run" not in text


def test_saved_comparison_and_control_integrity():
    from evaluations.knowledge_score import read
    from evaluations.skill_comparison_score import RUN, score

    rows = read(RUN)
    results = score(rows)
    for pair in results["pairs"].values():
        for arm in ("on", "off"):
            assert all(pair[arm].values())
    assert results["pairs"]["other"]["same_tool_sequence"] is False
    assert results["totals"]["on"]["requests"] == results["totals"]["off"]["requests"] == 7
    for edit in (
        {"model": "other-model"},
        {"inputs": "0" * 64},
        {"observations": ["1" * 64]},
        {"skills": ["representation_analysis"]},
        {"references": ["verify_coverage"]},
        {"arm": "on"},
    ):
        changed = rows.copy()
        changed[1] = changed[1] | edit
        with pytest.raises(ValueError):
            score(changed)
    with pytest.raises(ValueError):
        score(rows[:-1])
    with pytest.raises(ValueError):
        score([r | {"requests": 5} for r in rows])
    # A single incorrect verdict must count as a loss in either arm.
    for i in (0, 1):
        changed = rows.copy()
        changed[i] = changed[i] | {"answer": rows[i]["answer"].replace("YES", "NO")}
        assert not score(changed)["pairs"]["original"][rows[i]["arm"]]["verdict"]

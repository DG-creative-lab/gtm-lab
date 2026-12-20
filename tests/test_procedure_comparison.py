"""Check disclosure and spending boundaries without a provider. Human grading is in the guide."""

import asyncio
import io
import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.procedure_comparison import ORDER, Budget, compare
from gtm_lab.adapters.minilm import ASSETS, ROOT


def test_request_ceiling_and_control_guard():
    sent = []

    def reply(messages, info):
        sent.append(1)
        return ModelResponse(parts=[TextPart("OK")])

    async def trial():
        from pydantic_ai.messages import ModelRequest, UserPromptPart
        from pydantic_ai.models import ModelRequestParameters

        model = Budget(FunctionModel(reply))

        async def dispatch(text):
            await model.request(
                [ModelRequest(parts=[UserPromptPart(text)])], None, ModelRequestParameters()
            )

        with pytest.raises(RuntimeError, match="Unexpected procedure"):
            await dispatch("Elm desk")
        for i in range(12):
            model.before = model.sent
            for _ in range(4):
                await dispatch("read")
            with pytest.raises(RuntimeError, match="cap"):
                await dispatch("fifth")
        model.before = model.sent
        with pytest.raises(RuntimeError, match="cap"):
            await dispatch("over total")

    asyncio.run(trial())
    assert len(sent) == 48


@pytest.mark.skipif(
    not all((ROOT / name).is_file() for name in ASSETS), reason="Run make semantic-model"
)
def test_same_first_packet_except_for_workspace_guidance():
    packets = []

    def reply(messages, info):
        if len(messages) == 1:
            packets.append(json.loads(messages[0].parts[-1].content))
            return ModelResponse(parts=[ToolCallPart("read_brief", {})])
        return ModelResponse(parts=[TextPart("Checked")])

    buf = io.StringIO()
    asyncio.run(compare(buf, FunctionModel(reply)))
    rows = [json.loads(l) for l in buf.getvalue().splitlines()]
    assert len(packets) == len(rows) == 12
    for i, row in enumerate(rows):
        assert row["status"] == "complete" and row["requests"] == 2
        guidance = packets[i].pop("workspace_procedure", None)
        if not row["enabled"]:
            assert guidance is None
        elif (row["brand"], row["case"]) != ("Baywick", "destination"):
            assert guidance["task"] == row["case"]
        if i % 2:
            assert packets[i - 1] == packets[i]


def test_live_pairs_are_complete_and_comparable():
    source = Path(__file__).parents[1] / "evaluations/procedure_comparison_run.jsonl"
    rows = [json.loads(l) for l in source.read_text().splitlines()]
    assert len(rows) == 12 and len({r["model"] for r in rows}) == 1
    for (brand, task), left, right in zip(ORDER, rows[::2], rows[1::2], strict=True):
        assert left["fingerprint"] == right["fingerprint"]
        assert {left["enabled"], right["enabled"]} == {True, False}
        for r in (left, right):
            assert (r["brand"], r["case"]) == (brand, task)
            assert r["status"] == "complete" and r["origin"] == "model" and r["answer"]
            assert r["tools"] and 0 < r["requests"] <= 4
            assert r["loaded"] == (task if r["enabled"] else None)

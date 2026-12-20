"""No paid calls. Exercise model packets and the separate evidence oracle."""

import asyncio
import json
from io import StringIO
from unittest.mock import AsyncMock

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.investigation_score import RUN, assess, grade
from evaluations.investigation_trial import CASES, SCRIPTS, TurnBudget, run
from evaluations.knowledge_score import read


def test_same_packets_until_procedure_load():
    packets = []

    def model(messages, info):
        packet = json.loads(messages[-1].parts[-1].content)
        packets.append(packet)
        name = next(k for k, c in CASES.items() if c.product == packet["campaign"]["product"])
        path, decision = SCRIPTS[name]
        seen = packet["observations"]
        todo = path.split()[len(seen) :]
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {
                        "decision": "continue" if todo else decision,
                        "remaining": todo[:1],
                        "evidence": [] if todo else list(seen),
                    },
                )
            ]
        )

    out = StringIO()
    asyncio.run(run(out, FunctionModel(model)))
    rows = [json.loads(line) for line in out.getvalue().splitlines()]
    assert len(rows) == 8
    for i in range(0, 8, 2):
        steps = rows[i]["requests"]
        first, second = packets[:steps], packets[steps : steps * 2]
        assert first[0] == second[0] and not first[0]["procedures"]
        assert first[0]["observations"] == {}
        if rows[i]["case"] == "timer":
            assert "grain" not in first[0]["available"]
            assert "grain" in first[2]["available"]
        for a, b in zip(first[1:], second[1:], strict=True):
            for j, packet in enumerate((a, b)):
                assert bool(packet.pop("procedures")) == (rows[i + j]["arm"] == "on")
            assert a == b
        packets = packets[steps * 2 :]
    assert not packets
    assert all(r["status"] == "complete" for r in rows)


def test_interruption_retains_dispatch_count(monkeypatch):
    async def fail_after_dispatch(mission, chat, key, model, **kwargs):
        await model.request([], None, None)
        raise OSError("local failure after dispatch")

    monkeypatch.setattr("evaluations.investigation_trial.execute", fail_after_dispatch)
    out = StringIO()
    provider = FunctionModel(lambda *_: ModelResponse(parts=[]))
    provider.request = AsyncMock(return_value=ModelResponse(parts=[]))
    with pytest.raises(OSError):
        asyncio.run(run(out, provider))
    receipt = json.loads(out.getvalue())
    assert receipt["status"] == "interrupted" and receipt["requests"] == 1
    assert "local failure" not in out.getvalue()


def test_five_dispatches_include_errors():
    async def exercise():
        provider = FunctionModel(lambda *_: ModelResponse(parts=[]))
        provider.request = AsyncMock(side_effect=OSError)
        guard = TurnBudget(provider)
        for _ in range(5):
            with pytest.raises(OSError):
                await guard.request([], None, None)
        with pytest.raises(RuntimeError):
            await guard.request([], None, None)
        assert provider.request.await_count == 5

    asyncio.run(exercise())


def test_saved_investigations_fail_closed():
    rows = read(RUN)
    totals = grade(rows)
    for arm, extra in (("on", 2), ("off", 3)):
        assert totals[arm]["supported"] == totals[arm]["all_cited"] == 4
        assert totals[arm]["useful"] == 7
        assert totals[arm]["extra"] == extra
        assert totals[arm]["followups"] == 7 + extra
        assert totals[arm]["requests"] == 15 + extra
    with pytest.raises(ValueError):
        grade(rows[:-1])
    for delta in (
        {"inputs": rows[2]["inputs"]},
        {"requests": 6},
        {"findings": []},
        {"model": "different"},
        {"findings": rows[1]["findings"][::-1]},
        {"plans": [rows[0]["plans"][0] | {"remaining": ["flint", "grain"]}, *rows[0]["plans"][1:]]},
        {"loads": []},
        {"skill_digest": None},
        {"reads": ["grain", *rows[0]["reads"][1:]]},
    ):
        with pytest.raises(ValueError):
            grade([rows[0] | delta, *rows[1:]])
    with pytest.raises(ValueError):
        grade([rows[0], rows[1] | {"loads": rows[0]["loads"]}, *rows[2:]])
    row = rows[0]
    row["plans"][-1]["evidence"] = ["stockists"]
    assert assess(row)["decision"] and not assess(row)["supported"]
    row["plans"][-1]["decision"] = "unresolved"
    assert not assess(row)["decision"]

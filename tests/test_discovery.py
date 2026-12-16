"""Exercise the request boundary, including a second plugin and two interleaved turns."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from agent_workspace.adapters.models import offline
from agent_workspace.adapters.sqlite import Conflict, SQLiteStore
from agent_workspace.bootstrap import default_plugin
from agent_workspace.harness import Harness
from agent_workspace.harness.ports import Capability, Question
from agent_workspace.harness.skills import Skill, index_skills
from agent_workspace.workspace.settings import SEED


def scripted(actions, packets):
    def select(messages, info):
        step = len(packets)
        packets.append(str(messages))
        if step >= len(actions):
            return ModelResponse(parts=[TextPart("Answer")])
        name, args = actions[step]
        return ModelResponse(parts=[ToolCallPart(name, args)])

    return FunctionModel(select)


def ask(h, key, steps, packets):
    return asyncio.run(
        h.ask(key, Question(text="Investigate"), scripted(steps, packets), route="openai")
    )


@pytest.fixture
def engine(tmp_path):
    return Harness(default_plugin(), SQLiteStore(tmp_path / "run.sqlite", seed=SEED), offline)


def test_model_can_expand_after_evidence_without_replacing_report(engine):
    packets = []
    result = ask(
        engine,
        "memo",
        [("compare_offers", {}), ("load_capability", {"id": "presentation"})],
        packets,
    )
    assert result["status"] == "complete"
    assert len(packets) == 3
    assert "Executive summaries and analyst reports" in packets[0]
    for skill in engine.plugin.skills:
        assert skill.read() not in packets[0]
    assert (
        "cheapest eligible product" not in packets[0] and "cheapest eligible product" in packets[1]
    )
    assert "Give the commercial lead" not in packets[1] and "Give the commercial lead" in packets[2]
    assert "Use test_copy for a deterministic" not in packets[2]
    assert [(s["id"], s["tool"]) for s in result["skills"]] == [
        ("competitive_analysis", "compare_offers"),
        ("presentation", None),
    ]
    assert len(result["events"]) == 1 and result["report"] == result["events"][0]["result"]
    assert "Give the commercial lead" not in json.dumps(engine.store.history())
    following = []
    second = ask(engine, "next", [("read_brief", {})], following)
    assert [s["id"] for s in second["skills"]] == ["campaign_brief"]
    assert all("Give the commercial lead" not in packet for packet in following)


def test_duplicate_request_and_linked_load_only_once(engine):
    packets = []
    load = ("load_capability", {"id": "campaign_brief"})
    r = ask(engine, "dup", [load, load, ("read_brief", {})], packets)
    assert r["status"] == "complete"
    assert r["skills"] == [{"id": "campaign_brief", "label": "Campaign brief", "tool": None}]
    assert len(r["events"]) == 1


@pytest.mark.parametrize("requested", ["presentation", "../outside", "some_other_plugin"])
def test_loader_cannot_be_evidence(engine, requested):
    packets = []
    result = ask(engine, "attempt", [("load_capability", {"id": requested})], packets)
    assert result["status"] == "incomplete"
    assert result["events"] == [] and "report" not in result and "commentary" not in result
    assert [s["id"] for s in result["skills"]] == (
        ["presentation"] if requested == "presentation" else []
    )


def test_another_plugin_isolated_and_pinned_to_installed_files(tmp_path):
    root = tmp_path / "guides"
    skill_file = root / "audit" / "SKILL.md"
    skill_file.parent.mkdir(parents=True)
    skill_file.write_text("Use the approved accounting method.")
    spec = Skill(id="audit", label="Audit", description="Review accounting records.")
    store = SQLiteStore(tmp_path / "audit.sqlite", seed=SEED)

    def install():
        plugin = SimpleNamespace(
            instructions="Check the books.",
            version="ledger-v1",
            skills=index_skills(root, (spec,)),
            context=lambda q: {},
            tools=lambda q, rows: [
                Capability("ledger", "Review the ledger.", lambda: {"answer": "ok"}, "audit")
            ],
        )
        return Harness(plugin, store, offline)

    first = install()
    packets = []
    result = ask(first, "original", [("ledger", {})], packets)
    assert result["status"] == "complete"
    assert "accounting method" not in packets[0] and "accounting method" in packets[1]
    assert "visibility_measurement" not in packets[0]
    skill_file.write_text("Revised accounting guidance.")
    assert ask(first, "original", [], []) == result
    failed = ask(first, "changed", [("ledger", {})], [])
    assert failed["status"] == "incomplete" and "report" not in failed and not failed["skills"]
    second = install()
    with pytest.raises(Conflict):
        ask(second, "original", [], [])
    packets = []
    updated = ask(second, "new", [("ledger", {})], packets)
    assert "context" not in updated and "Revised accounting guidance" in packets[1]


def test_concurrent_turns_have_independent_skill_state(engine):
    async def run():
        return await asyncio.gather(
            engine.ask("first", Question(text="Compare offers")),
            engine.ask("second", Question(text="Check the sources")),
        )

    first, second = asyncio.run(run())
    assert [s["id"] for s in first["skills"]] == ["competitive_analysis"]
    assert [s["id"] for s in second["skills"]] == ["representation_analysis"]


def test_model_can_start_with_a_specialist_before_picking_evidence(engine):
    packets = []
    result = ask(
        engine,
        "target",
        [("load_capability", {"id": "audience_research"}), ("read_brief", {})],
        packets,
    )
    assert result["status"] == "complete"
    assert "Treat profiles as hypotheses" not in packets[0]
    assert "Treat profiles as hypotheses" in packets[1]
    assert (
        "When a constraint is missing" not in packets[1]
        and "When a constraint is missing" in packets[2]
    )
    assert [s["id"] for s in result["skills"]] == ["audience_research", "campaign_brief"]


def test_loads_spend_the_existing_tool_budget(engine):
    packets = []
    actions = [
        ("load_capability", {"id": id_})
        for id_ in ("campaign_brief", "presentation", "product_discovery", "audience_research")
    ]
    result = ask(engine, "budget", [*actions, ("read_brief", {})], packets)
    assert result["status"] == "incomplete"
    assert not result["events"] and "report" not in result
    assert len(result["skills"]) == 4 and len(packets) == 5

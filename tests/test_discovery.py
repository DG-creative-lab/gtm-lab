"""Exercise the request boundary, including a second plugin and two interleaved turns."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from gtm_lab.adapters.models import offline
from gtm_lab.adapters.sqlite import Conflict, SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Capability, Question
from gtm_lab.harness.skills import Skill, index_skills
from gtm_lab.workspace.settings import SEED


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
    assert [s["id"] for s in second["skills"]] == ["research_scope"]
    assert all("Give the commercial lead" not in packet for packet in following)


def test_duplicate_request_and_linked_load_only_once(engine):
    packets = []
    load = ("load_capability", {"id": "research_scope"})
    r = ask(engine, "dup", [load, load, ("read_brief", {})], packets)
    assert r["status"] == "complete"
    assert r["skills"] == [{"id": "research_scope", "label": "Research scope", "tool": None}]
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
    header = "---\nname: audit\ndescription: Review accounting records.\n---\n"
    skill_file.write_text(header + "Use the approved accounting method.")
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
    skill_file.write_text(header + "Revised accounting guidance.")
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
    assert [s["id"] for s in result["skills"]] == ["audience_research", "research_scope"]


def test_loads_spend_the_existing_tool_budget(engine):
    packets = []
    actions = [
        ("load_capability", {"id": id_})
        for id_ in ("research_scope", "presentation", "visibility_measurement", "audience_research")
    ]
    result = ask(engine, "budget", [*actions, ("read_brief", {})], packets)
    assert result["status"] == "incomplete"
    assert not result["events"] and "report" not in result
    assert len(result["skills"]) == 4 and len(packets) == 5


def test_digital_coverage_progressive_references(engine):
    packets = []
    result = ask(engine, "memo", [("discover_sources", {}), ("verify_coverage", {})], packets)
    assert result["status"] == "complete"
    assert [s["id"] for s in result["skills"]] == ["digital_coverage"]
    assert [s["tool"] for s in result["skill_references"]] == [
        "discover_sources",
        "verify_coverage",
    ]
    assert ["Add spelling variants" in p for p in packets] == [False, True, True]
    assert ["A price on a sold-out page" in p for p in packets] == [False, False, True]
    following = []
    ask(engine, "memo", [("read_brief", {})], following)
    assert all(
        "Add spelling variants" not in p and "A price on a sold-out page" not in p
        for p in following
    )


def test_verification_alone_skips_discovery_reference(engine):
    packets = []
    result = ask(
        engine,
        "memo",
        [("load_capability", {"id": "digital_coverage"}), ("verify_coverage", {})],
        packets,
    )
    assert result["status"] == "complete"
    assert len(result["skills"]) == 1
    assert all("Add spelling variants" not in p for p in packets)
    assert ["A price on a sold-out page" in p for p in packets] == [False, False, True]


def test_skill_reference_integrity(tmp_path):
    from gtm_lab.harness.skills import revision

    folder = tmp_path / "audit"
    refs = folder / "references"
    refs.mkdir(parents=True)
    skill = folder / "SKILL.md"
    header = "---\nname: audit\ndescription: Review accounting records.\n---\n"
    spec = Skill(id="audit", label="Audit", description="Review accounting records.")
    skill.write_text(header + "[Read](references/../private.md)")
    with pytest.raises(ValueError):
        index_skills(tmp_path, (spec,))
    skill.write_text(header + "[Read](references/check-records.md)")
    ref = refs / "check-records.md"
    ref.write_text("Initial guidance")
    installed = index_skills(tmp_path, (spec,))
    assert installed[0].reference("check_records") == "Initial guidance"
    assert installed[0].reference("../../other") is None
    ref.write_text("Updated guidance")
    with pytest.raises(ValueError):
        installed[0].reference("check_records")
    assert revision("1", installed) != revision("1", index_skills(tmp_path, (spec,)))
    ref.unlink()
    ref.symlink_to(skill)
    with pytest.raises(ValueError):
        index_skills(tmp_path, (spec,))


@pytest.mark.parametrize(
    "actions,skill",
    [
        (["read_brief", "resolve_research_scope"], "research_scope"),
        (["inspect_coverage", "next_capture"], "visibility_measurement"),
        (["test_copy", "plan_retest"], "intervention_design"),
    ],
)
def test_one_complete_procedure_per_workflow(engine, actions, skill):
    packets = []
    result = ask(engine, "procedure", [(action, {}) for action in actions], packets)
    assert result["status"] == "complete"
    assert [evt["tool"] for evt in result["events"]] == actions
    assert [item["id"] for item in result["skills"]] == [skill]
    assert not result["skill_references"]
    assert all("Report the best eligible staging comparison" not in p for p in packets)
    assert all(action in packets[1] for action in actions)


def test_storefront_reference_needs_its_own_tool(engine):
    packets = []
    result = ask(engine, "storefront", [("simulate_interventions", {})], packets)
    assert result["status"] == "complete"
    assert result["skill_references"] == [
        {"skill": "intervention_design", "tool": "simulate_interventions"}
    ]
    assert ["Report the best eligible staging comparison" in p for p in packets] == [False, True]

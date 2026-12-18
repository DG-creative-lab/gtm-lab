"""Resumption must spend only on changed work in the active chat."""

import asyncio
import json

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations import resume_trial as study
from gtm_lab.adapters.sqlite import Conflict
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness.planner import execute
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import resumption, uk_scan


@pytest.fixture
def view(tmp_path, monkeypatch):
    monkeypatch.setattr(uk_scan, "_read_html", lambda url: pytest.fail("unexpected page request"))
    path = tmp_path / "trial.db"
    thread = asyncio.run(study.restore(path))
    return study.reopen(path, thread)


def test_restart_then_changed_evidence_and_exact_references(view):
    original = view.research_head()
    assert study.prepare(view).ready == ["baseline"]
    study.add_export(view)
    mission = study.prepare(view)
    assert mission.reasons == {"baseline": "Previously deferred", "feed": "Evidence changed"}
    assert set(mission.tools) == {"saved_feed", "saved_baseline"}
    result = asyncio.run(execute(mission, view, "new"))
    assert result["status"] == "complete"
    assert result["autonomy"]["plans"][-1]["evidence"] == ["saved_baseline", "saved_feed"]
    assert "PRIVATE_COLUMN" not in json.dumps(result)
    items = {i["key"]: i for i in result["report"]["programme"]["items"]}
    assert items["identity"]["status"] == "Open" and items["identity"]["source"] == "programme"
    assert items["destination"]["source"] == "programme"
    assert "Shared link omits House Decaf" in items["feed"]["finding"]
    assert not study.prepare(study.reopen(view.path, view.thread)).ready
    assert view.follow_up_result("programme") == original["result"]
    with pytest.raises(Conflict):
        asyncio.run(execute(mission, view, "concurrent"))
    assert asyncio.run(execute(mission, view, "new")) == result


@pytest.mark.parametrize("key", ["priorities", "programme", "first"])
def test_feedback_blocks_descendants(view, key):
    asyncio.run(execute(study.prepare(view), view, "first"))
    study.add_export(view)
    queued = study.prepare(view)
    view.review_answer(key, "revise", None, 0)
    assert view.research_head()["blocked"]
    with pytest.raises(Conflict):
        asyncio.run(execute(queued, view, "after"))
    assert not resumption.inspect_head(load_plugin(view), [], view.research_head())["ready"]


def test_pending_is_never_automatically_retried(view):
    view.start("pending", {"mode": "resume", "scope": study.prepare(view).run_scope})
    preview = resumption.inspect_head(load_plugin(view), [], view.research_head())
    assert not preview["ready"] and "unfinished" in preview["message"]


def test_interruption_preserves_checks_without_issuing_a_conclusion(view):
    study.add_export(view)
    packets = []

    def respond(messages, info):
        packets.append(str(messages))
        if len(packets) > 1:
            raise RuntimeError("PRIVATE_MESSAGE")
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {"remaining": ["saved_feed"], "decision": "continue", "evidence": []},
                )
            ]
        )

    run = asyncio.run(execute(study.prepare(view), view, "partial", FunctionModel(respond)))
    assert run["status"] == "incomplete" and "report" not in run
    assert "PRIVATE" not in json.dumps([packets, run])
    next_turn = study.prepare(view)
    assert next_turn.ready == ["baseline"]
    assert next_turn.carried["feed"]["status"] == "Human review"
    assert next_turn.carried["destination"]["source"] == "programme"


def test_reject_other_shopper_and_amended_campaign(view):
    head = view.research_head()
    with pytest.raises(ValueError):
        resumption.Resume(load_plugin(view), Question(text="Continue", case="C"), [], head)
    head["result"]["autonomy"]["checkpoint"]["campaign"] = "amended"
    assert not resumption.inspect_head(load_plugin(view), [], head)["ready"]


def test_new_safety_gate_supersedes_unfinished_work(view):
    plugin = load_plugin(view)
    slot = next(k for k, v in plugin.study.plan.items() if v["case"] == "C")
    view.add(
        {
            "slot": slot,
            **plugin.study.plan[slot],
            "review": {"label": "incompatible"},
            "origin": "operator",
            "revision": plugin.study.revision,
        }
    )
    mission = study.prepare(view)
    assert mission.ready == ["safety"]
    assert "Shopper baseline" in mission.preview()["waiting"]
    assert not mission.public


def test_live_restart_record_is_immutable():
    from evaluations.resume_score import PUBLIC, RUN, replay

    data = replay(RUN.read_bytes())
    assert all(data["checks"].values())
    assert data == json.loads(PUBLIC.read_bytes())
    with pytest.raises(ValueError):
        replay(RUN.read_bytes() + b" ")


@pytest.mark.parametrize(
    "mutation", ["public", "wrong", "source", "promotion", "citation", "repeat"]
)
def test_replay_rejects_misleading_updates(mutation):
    from evaluations.resume_score import RUN, score

    record = json.loads(RUN.read_bytes())
    result = record["result"]
    items = {i["key"]: i for i in result["report"]["programme"]["items"]}
    if mutation == "public":
        result["events"][0]["result"]["public"] = True
    elif mutation == "wrong":
        items["feed"]["reason"] = "New question"
    elif mutation == "source":
        items["destination"].pop("source")
    elif mutation == "promotion":
        items["identity"]["status"] = "Verified"
    elif mutation == "citation":
        result["autonomy"]["plans"][-1]["evidence"].append("shared_page")
    else:
        record["after"]["ready"] = ["feed"]
    assert not all(score(record).values())


def test_multiple_continuations_preserve_source_and_ignore_unrelated_shopper(view):
    asyncio.run(execute(study.prepare(view), view, "baseline"))
    plugin = load_plugin(view)
    slot = next(k for k, v in plugin.study.plan.items() if v["case"] == "C")
    view.add(
        {
            "slot": slot,
            **plugin.study.plan[slot],
            "review": {"label": "absent"},
            "origin": "operator",
            "revision": plugin.study.revision,
        }
    )
    assert not study.prepare(view).ready
    study.add_export(view)
    update = study.prepare(view)
    assert update.ready == ["feed"]
    result = asyncio.run(execute(update, view, "export"))
    items = {i["key"]: i for i in result["report"]["programme"]["items"]}
    assert items["baseline"]["source"] == "baseline"
    assert items["identity"]["source"] == "programme"
    assert items["destination"]["source"] == "programme"
    assert "source" not in items["feed"]
    assert not study.prepare(view).ready


def test_legacy_checkpoint_requires_identical_evidence(view):
    head = view.research_head()
    head["result"]["autonomy"].pop("checkpoint")
    plugin = load_plugin(view)
    head["result"]["autonomy"]["snapshot"] = study.objectives.snapshot(plugin.study, [])
    preview = resumption.inspect_head(plugin, [], head)
    assert [i["label"] for i in preview["ready"]] == ["Shopper baseline"]
    study.add_export(view)
    assert not resumption.inspect_head(load_plugin(view), [], head)["ready"]

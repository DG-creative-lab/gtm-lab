"""Restore a recorded public case in an isolated workspace. Only the resume turn can be live."""

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness.planner import execute
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import merchant, objectives, programme, resumption
from gtm_lab.workspace.settings import SEED

from . import programme_score

RUN = Path(__file__).with_name("resume_run.json")


async def restore(path):
    store = SQLiteStore(path, seed=SEED)
    thread = store.create_chat("Replay the Grind UK ten-pack")
    view = store.scoped(SEED.id, thread)
    plugin = load_plugin(view)
    case = plugin.study.data.default_case
    question = Question(text=objectives.QUESTION, case=case)
    parent = await execute(objectives.ObjectiveMission(plugin, question, []), view, "priorities")
    # Rebuild the input digests for the original, pre-checkpoint demo reference.
    raw = programme_score.RUN.read_bytes()
    assert all(programme_score.replay(raw)["checks"].values())
    record = json.loads(raw)
    if record["autonomy"]["snapshot"] != objectives.snapshot(plugin.study, []):
        # The trial had no persisted project ID. Verify that this is the only difference.
        from gtm_lab.bootstrap import default_plugin

        original = default_plugin()
        # Main later added reviewed one-off purchase terms to two seed listings.
        # Reconstruct the frozen input, verify its seal, then bind the unchanged
        # historical observations to the current project for this local replay.
        historical = []
        removed = []
        for page in original.study.board.pages:
            finding = page.finding
            if (
                finding
                and finding.reviewer == "Research"
                and finding.one_off is True
                and finding.one_off_price
            ):
                removed.append((page.url, finding.one_off_price))
                page = page.model_copy(
                    update={
                        "finding": finding.model_copy(update={"one_off": None, "one_off_price": ""})
                    }
                )
            historical.append(page)
        assert sorted(price for _, price in removed) == ["£14.25", "£4.85"]
        original.study.board = original.study.board.model_copy(update={"pages": historical})
        assert record["autonomy"]["snapshot"] == objectives.snapshot(original.study, [])
    mission = programme.Programme(plugin, question, [], parent, 4)
    record["autonomy"]["checkpoint"] = mission.checkpoint(record)
    view.start(
        "programme",
        {"mode": "programme", "scope": mission.run_scope, "question": question.model_dump()},
    )
    view.finish("programme", record)
    return thread


def reopen(path, thread):
    return SQLiteStore(path, seed=SEED).scoped(SEED.id, thread)


def add_export(view):
    study = load_plugin(view).study
    state = study.merchant
    previous = merchant.revision(state)
    action = merchant.Action(
        action="import",
        revision=previous,
        brand="grind",
        content=f"id,title,link,price,availability,item_group_id,private\nPODTRIAL-D,Grind House Decaf 10 pods,{merchant.TASTER},4.75 GBP,in_stock,example,PRIVATE_COLUMN",
    )
    updated = merchant.update(state, action)
    view.save_merchant(study.revision, previous, merchant.revision(updated), updated)


def prepare(view):
    question = Question(
        text="Synthetic export in a demo workspace. " + resumption.QUESTION, case="B"
    )
    return resumption.Resume(load_plugin(view), question, view.captures(), view.research_head())


async def trial(model=None):
    with TemporaryDirectory() as folder:
        path = Path(folder) / "study.sqlite"
        thread = await restore(path)
        view = reopen(path, thread)
        add_export(view)
        mission = prepare(view)
        if set(mission.tools) != {"saved_baseline", "saved_feed"} or mission.public:
            raise RuntimeError("Unexpected local capabilities")
        result = await execute(
            mission, view, "resumed", model, route="personal" if model else "offline"
        )
        return {"result": result, "after": prepare(reopen(path, thread)).preview()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.live:
        from gtm_lab.adapters.models import live
        from gtm_lab.server import personal_key

        key = personal_key()
        if not key:
            raise SystemExit("Personal connection unavailable")
        with RUN.open("x") as f:
            record = asyncio.run(trial(live("openai", key=key)))
            f.write(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    else:
        record = asyncio.run(trial())
    result = record["result"]
    print(
        result["status"],
        len(result["calls"]),
        [e["tool"] for e in result["events"]],
        record["after"],
    )


if __name__ == "__main__":
    main()

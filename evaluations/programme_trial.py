"""Build the parent locally. Only the bounded coordination turn may use an external model."""

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.adapters.models import live
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness.planner import execute
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import objectives, programme
from gtm_lab.workspace.settings import ProjectSeed

RUN = Path(__file__).with_name("programme_run.json")


async def trial(model=None, *, reader=None, pages=4, scenario=None):
    plugin, rows = scenario or (default_plugin(), [])
    case = plugin.study.data.default_case
    with TemporaryDirectory() as tmp:
        store = SQLiteStore(
            Path(tmp) / "trial.sqlite", seed=ProjectSeed("sample", "Research", "brief")
        )
        chat = store.scoped("sample", store.create_chat("Research programme"))
        agenda = objectives.ObjectiveMission(
            plugin, Question(text=objectives.QUESTION, case=case), rows
        )
        prior = await execute(agenda, chat, "priorities")
        mission = programme.Programme(
            plugin, Question(text=programme.QUESTION, case=case), rows, prior, pages, reader=reader
        )
        return await execute(
            mission, chat, "programme", model, route="personal" if model is not None else "offline"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    from gtm_lab.server import personal_key

    key = personal_key()
    if not key:
        raise SystemExit("Personal connection unavailable")
    with RUN.open("x") as f:
        result = asyncio.run(trial(live("openai", key=key)))
        f.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(
        result["status"],
        len(result["calls"]),
        [e["tool"] for e in result["events"]],
        result.get("message"),
    )


if __name__ == "__main__":
    main()

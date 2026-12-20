"""One bounded research trial. Opening or grading its record is entirely offline."""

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
from gtm_lab.plugins.ai_visibility.pilots.research import QUESTION, DestinationResearch
from gtm_lab.workspace.settings import ProjectSeed

RUN = Path(__file__).with_name("research_run.json")


async def trial(model, reader=None):
    with TemporaryDirectory() as tmp:
        store = SQLiteStore(
            Path(tmp) / "trial.sqlite", seed=ProjectSeed("sample", "Research", "brief")
        )
        chat = store.scoped("sample", store.create_chat("Trial"))
        mission = DestinationResearch(default_plugin(), Question(text=QUESTION), reader=reader)
        return await execute(
            mission, chat, "research", model, route="personal" if model is not None else "offline"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    if not parser.parse_args().live:
        print("Use evaluations.research_score for offline replay.")
        return
    from gtm_lab.server import personal_key

    key = personal_key()
    if not key:
        raise SystemExit("Personal connection unavailable")
    model = live("openai", key=key)
    with RUN.open("x") as f:
        result = asyncio.run(trial(model))
        f.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(
        result["status"],
        len(result["calls"]),
        [e["tool"] for e in result["events"]],
        result.get("error"),
    )


if __name__ == "__main__":
    main()

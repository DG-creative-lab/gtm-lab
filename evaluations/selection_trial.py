"""Single-use model exercise on the public UK retail project."""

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
from gtm_lab.plugins.ai_visibility.pilots.source_selection import QUESTION, SourceSelection
from gtm_lab.workspace.settings import ProjectSeed

RUN = Path(__file__).with_name("selection_run.json")


async def trial(model=None, *, reader=None, plugin=None):
    with TemporaryDirectory() as tmp:
        store = SQLiteStore(
            Path(tmp) / "trial.sqlite", seed=ProjectSeed("sample", "Research", "brief")
        )
        chat = store.scoped("sample", store.create_chat("Trial"))
        mission = SourceSelection(
            plugin or default_plugin(), Question(text=QUESTION), reader=reader
        )
        return await execute(
            mission, chat, "selection", model, route="personal" if model is not None else "offline"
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
        [(e["tool"], e["result"]["state"]) for e in result["events"]],
        result.get("report", {}).get("decision"),
    )


if __name__ == "__main__":
    main()

"""One synthetic objective-decomposition exercise with an exclusive live trace."""

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.adapters.models import live
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.campaigns.brief import Campaign
from gtm_lab.harness.planner import execute
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility.domain.observation import Capture
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.objectives import QUESTION, ObjectiveMission
from gtm_lab.plugins.ai_visibility.plugin import Visibility
from gtm_lab.workspace.settings import ProjectSeed

RUN = Path(__file__).with_name("objectives_run.json")


DIAGNOSTIC = RUN.with_name("objectives_diagnostic.json")


def fixture():
    campaign = Campaign.model_validate(
        {
            "brief": {
                "brand": "Fernwick",
                "market": "UK",
                "item": "Trail 28 mm replacement bottle cap",
                "goal": "Improve visibility for compatible bottle owners without encouraging wrong-size purchases.",
                "audience": "Walkers with a Trail bottle",
                "behaviour": "Replace a lost cap before a walking trip",
                "platforms": "Assistant Pine, Assistant Bay",
                "dataset": "Fictional campaign. All observations are synthetic.",
            },
            "profiles": {
                "trail": {"label": "28 mm bottle owner", "expected": "Fits"},
                "wide": {"label": "42 mm bottle owner", "expected": "No fit"},
            },
            "default_case": "trail",
            "plan": {
                key: {
                    "case": case,
                    "prompt": f"Which replacement cap fits a {size} mm bottle?",
                    "surface": "Assistant Pine",
                    "repeat": repeat,
                }
                for key, case, size, repeat in [
                    ("T1", "trail", 28, 1),
                    ("T2", "trail", 28, 2),
                    ("W1", "wide", 42, 1),
                ]
            },
        }
    )
    study = Study(campaign)
    rows = [
        study.review(
            Capture.model_validate(
                {
                    "slot": key,
                    "observed_at": "2026-01-05T09:00:00Z",
                    "prompt": study.plan[key]["prompt"],
                    "setup": "Fictional session",
                    "text": "Synthetic capture",
                    "review": {
                        "label": label,
                        "note": "Synthetic review",
                        "source": "https://fernwick.example/trail",
                    },
                }
            )
        )
        for key, label in [("T1", "absent"), ("W1", "incompatible")]
    ]
    return Visibility(study), rows


async def trial(model=None, *, scenario=None, question=None):
    plugin, rows = scenario or fixture()
    with TemporaryDirectory() as root:
        store = SQLiteStore(
            Path(root) / "trial.sqlite", seed=ProjectSeed("sample", "Synthetic only", "brief")
        )
        chat = store.scoped("sample", store.create_chat("Research objectives"))
        mission = ObjectiveMission(plugin, question or Question(text=QUESTION), rows)
        return await execute(
            mission, chat, "objectives", model, route="personal" if model is not None else "offline"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--diagnostic", action="store_true")
    options = parser.parse_args()
    from gtm_lab.server import personal_key

    key = personal_key()
    if not key:
        raise SystemExit("No configured connection")
    with (DIAGNOSTIC if options.diagnostic else RUN).open("x") as f:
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

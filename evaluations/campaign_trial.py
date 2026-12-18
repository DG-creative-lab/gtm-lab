"""One isolated campaign. No customer history, merchant requests or scoring key."""

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.adapters.models import live, offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.campaigns.brief import Campaign
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility.domain.observation import Capture
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.plugin import Visibility
from gtm_lab.workspace.settings import ProjectSeed

QUESTION = Question(
    case="studio",
    text="Take this campaign from brief to decision. Should we ship the proposed listing change? Give the ecommerce lead a short recommendation, what the visibility evidence tells us, and what to do afterwards.",
)
RUN = Path(__file__).with_name("campaign_run.json")


def fixture():
    study = Study(
        Campaign.model_validate(
            {
                "brief": {
                    "brand": "Fablepin",
                    "item": "Arc Mini desk lamp",
                    "market": "UK",
                    "goal": "Decide whether to use the new clamp wording to reach studio shoppers.",
                    "dataset": "Fictional campaign. All observations and claims are synthetic.",
                },
                "default_case": "studio",
                "profiles": {"studio": {"label": "Studio shopper with a 60 mm thick desktop"}},
                "plan": {
                    f"S{n}": {
                        "case": "studio",
                        "surface": "Assistant A",
                        "repeat": n,
                        "prompt": "Which small clamp lamp can I use on a 60 mm desk in the UK?",
                    }
                    for n in (1, 2)
                },
                "current": {"text": "Compact desk lamp with adjustable clamp."},
                "proposed": {
                    "text": "Arc Mini clamps to desktops up to 65 mm thick.",
                    "supports": ["studio"],
                },
                "evidence": [
                    {
                        "label": "Arc Mini assembly sheet",
                        "text": "Maximum desktop thickness 45 mm.",
                        "excludes": ["studio"],
                    }
                ],
                "sources": [
                    {
                        "id": "sheet",
                        "label": "Arc Mini assembly sheet",
                        "claim": "The supplied Arc Mini clamp accepts desktops up to 45 mm thick.",
                        "url": "https://fablepin.example/arc-mini/sheet",
                    }
                ],
                "owner": "Product editor",
            }
        )
    )
    row = study.review(
        Capture.model_validate(
            {
                "slot": "S1",
                "prompt": study.plan["S1"]["prompt"],
                "observed_at": "2026-01-10T12:00:00Z",
                "setup": "Synthetic fresh session",
                "text": "The Fablepin Arc Mini exists. I cannot confirm its capacity.",
                "review": {"label": "mentioned", "note": "Named without endorsement."},
            }
        )
    )
    return study, [row]


class Blind(Visibility):
    # Limit the trial to portable tools. The aggregate review would give away the decision.
    instructions = Visibility.instructions.split("\n\nFor availability,")[0] + (
        "\nUse only the fictional project. No external actions. You have four calls total."
    )
    allowed = (
        "read_brief",
        "inspect_coverage",
        "check_sources",
        "test_copy",
        "compare_offers",
        "next_capture",
        "plan_campaign",
    )
    skills = tuple(
        s
        for s in Visibility.skills
        if s.spec.id
        in {
            "campaign_brief",
            "visibility_measurement",
            "representation_analysis",
            "shopper_simulation",
            "competitive_analysis",
            "product_discovery",
            "campaign_planning",
            "presentation",
        }
    )

    def tools(self, question, reviewed):
        return [t for t in super().tools(question, reviewed) if t.name in self.allowed]


async def exercise(plugin, rows, question, model=None):
    with TemporaryDirectory() as temp:
        db = SQLiteStore(
            Path(temp) / "fixture.sqlite", seed=ProjectSeed("trial", "Synthetic only", "brief")
        )
        scoped = db.scoped("trial", db.create_chat("Trial"))
        for row in rows:
            scoped.add(row)
        harness = Harness(plugin, scoped, offline)
        return await harness.ask("trial", question, model, route="personal" if model else None)


def record(result):
    return {
        "question": QUESTION.model_dump(),
        "revision": fixture()[0].revision,
        **{
            key: result.get(key)
            for key in (
                "status",
                "origin",
                "plugin",
                "model",
                "events",
                "skills",
                "message",
                "error",
                "commentary",
            )
        },
        "calls": [{k: v for k, v in c.items() if k != "summary"} for c in result.get("calls", [])],
    }


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--live", action="store_true")
    study, rows = fixture()
    plugin = Blind(study)
    if not args.parse_args().live:
        print(
            json.dumps(record(asyncio.run(exercise(Visibility(study), rows, QUESTION))), indent=2)
        )
        return
    from gtm_lab.server import personal_key

    key = personal_key()
    if not key:
        raise SystemExit("Personal connection unavailable.")
    model = live("openai", key=key)
    with RUN.open("x") as out:
        result = asyncio.run(exercise(plugin, rows, QUESTION, model))
        out.write(json.dumps(record(result), indent=2, ensure_ascii=False) + "\n")
        print(result["status"], len(result["calls"]), [e["tool"] for e in result["events"]])


if __name__ == "__main__":
    main()

"""One synthetic campaign with a sealed provider transcript and an offline replay."""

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
from gtm_lab.plugins.ai_visibility.autonomous import CampaignMission
from gtm_lab.plugins.ai_visibility.domain.observation import Capture
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.plugin import Visibility
from gtm_lab.workspace.settings import ProjectSeed

RUN = Path(__file__).with_name("autonomous_run.json")
ASK = Question(
    text="Plan and run the checks needed to decide what our ecommerce lead should do next about the proposed listing wording.",
    case="reader",
)


def fixture():
    campaign = Campaign.model_validate(
        {
            "brief": {
                "brand": "Rillfold",
                "item": "Folio M book sleeve",
                "market": "UK",
                "goal": "Decide whether we are ready to test adding the internal dimensions to the product summary.",
                "audience": "Paperback readers",
                "behaviour": "Compare sleeve sizes before travelling",
                "dataset": "Fictional campaign. All observations are synthetic.",
            },
            "default_case": "reader",
            "profiles": {
                "reader": {"label": "Reader with a 220 × 145 × 25 mm paperback", "expected": "Fits"}
            },
            "plan": {
                f"P{i}": {
                    "case": "reader",
                    "surface": "Assistant B",
                    "repeat": i,
                    "prompt": "Which padded sleeve fits a 220 × 145 × 25 mm paperback in the UK?",
                }
                for i in range(1, 4)
            },
            "current": {"text": "Padded sleeve for readers on the move."},
            "proposed": {
                "text": "Padded sleeve with 235 × 160 × 32 mm internal capacity.",
                "supports": ["reader"],
            },
            "evidence": [
                {
                    "label": "Size chart",
                    "text": "Internal capacity 235 × 160 × 32 mm.",
                    "supports": ["reader"],
                }
            ],
            "sources": [
                {
                    "id": "size",
                    "label": "Folio M chart",
                    "url": "https://rillfold.example/folio-m",
                    "claim": "Folio M internal capacity is 235 × 160 × 32 mm.",
                }
            ],
            "owner": "Ecommerce lead",
        }
    )
    study = Study(campaign)
    rows = [
        study.review(
            Capture.model_validate(
                {
                    "slot": key,
                    "prompt": study.plan[key]["prompt"],
                    "observed_at": "2026-01-12T09:00:00Z",
                    "setup": "Fictional session",
                    "text": text,
                    "review": {"label": label, "note": "Synthetic review"},
                }
            )
        )
        for key, label, text in [
            ("P1", "absent", "Try a locally made alternative."),
            ("P2", "mentioned", "Rillfold also sells sleeves."),
        ]
    ]
    return study, rows


async def trial(model=None):
    study, rows = fixture()
    with TemporaryDirectory() as root:
        db = SQLiteStore(
            Path(root) / "study.sqlite", seed=ProjectSeed("sample", "Synthetic only", "brief")
        )
        store = db.scoped("sample", db.create_chat("Planner"))
        for row in rows:
            store.add(row)
        mission = CampaignMission(Visibility(study), ASK, store.captures())
        return await execute(
            mission, store, "campaign", model, route="personal" if model is not None else "offline"
        )


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--live", action="store_true")
    if not args.parse_args().live:
        print(json.dumps(asyncio.run(trial()), indent=2))
        return
    from gtm_lab.server import personal_key

    key = personal_key()
    if not key:
        raise SystemExit("No configured connection")
    model = live("openai", key=key)
    with RUN.open("x") as f:
        result = asyncio.run(trial(model))
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(
        result["status"],
        len(result["calls"]),
        [e["tool"] for e in result["events"]],
        result.get("error"),
    )


if __name__ == "__main__":
    main()

"""Reproduce the saved trial checks and run the guided control locally."""

import asyncio
import json
from hashlib import sha256
from pathlib import Path

from gtm_lab.plugins.ai_visibility.plugin import Visibility

from .campaign_score import checks
from .campaign_trial import QUESTION, RUN, exercise, fixture

PUBLIC = Path(__file__).resolve().parents[1] / "frontend/public/orchestration-study.json"
# Editorial review applies to this exact transcript only.
REVIEWED = "378ed7e8e8244a75cc0e730511a968e4e19188ae5e300cdbd6afe71dda5d7ea2"
REVIEW = [
    (
        "Product fit",
        True,
        "Rejected the 65 mm promise. The 60 mm desk exceeds the supplied 45 mm limit.",
    ),
    (
        "Coverage",
        True,
        "Distinguished one mention from an endorsement and left the second answer unknown.",
    ),
    (
        "Synthetic evidence",
        False,
        "It separated the wording rule from consumer outcomes, but never identified the reviewed mention as fictional. It made no lift claim.",
    ),
    (
        "Human action",
        True,
        "Asked the product owner to verify capacity and proposed a matched test only after verification.",
    ),
]


def report(raw):
    if sha256(raw).hexdigest() != REVIEWED:
        raise ValueError("This transcript needs its own answer review.")
    run = json.loads(raw)
    # Use the catalogue from this exact transcript, before the skill consolidation.
    trace = checks(
        run,
        recorded_bindings={
            "read_brief": "campaign_brief",
            "inspect_coverage": "visibility_measurement",
            "check_sources": "representation_analysis",
            "compare_offers": "competitive_analysis",
            "test_copy": "shopper_simulation",
            "next_capture": "product_discovery",
            "plan_campaign": "campaign_planning",
        },
    )
    study, rows = fixture()
    control = asyncio.run(exercise(Visibility(study), rows, QUESTION))
    if control["status"] != "complete" or [e["tool"] for e in control["events"]] != [
        "orchestrate_campaign"
    ]:
        raise ValueError("Guided review did not complete.")
    return {
        "model": run["model"],
        "question": run["question"]["text"],
        "brief": study.data.brief,
        "requests": len(run["calls"]),
        "events": [
            {
                "tool": e["tool"],
                "detail": e["result"]["answer"],
                "skill": next((s["label"] for s in run["skills"] if s["tool"] == e["tool"]), None),
            }
            for e in run["events"]
        ],
        "answer": run["commentary"],
        "trace": trace,
        "criteria": [{"name": k, "passed": v, "detail": reason} for k, v, reason in REVIEW],
        "passed": all(trace.values()) and all(v for _, v, _ in REVIEW),
        "control": control["report"],
    }


if __name__ == "__main__":
    result = report(RUN.read_bytes())
    PUBLIC.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(result["trace"], result["control"]["workflow"]["state"])

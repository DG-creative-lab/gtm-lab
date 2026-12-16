"""Paired test of approved methods. Freeze cases and rationale criteria before calling Terra."""

import argparse
import asyncio
import json
import secrets
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_workspace.adapters.models import MODEL_ID, live, offline
from agent_workspace.adapters.sqlite import SQLiteStore
from agent_workspace.campaigns.brief import Campaign
from agent_workspace.harness import Harness
from agent_workspace.harness.evaluation import VERSION
from agent_workspace.harness.ports import Question
from agent_workspace.plugins.ai_visibility.domain.study import Study
from agent_workspace.plugins.ai_visibility.plugin import Visibility
from agent_workspace.workspace.settings import ProjectSeed


@dataclass(frozen=True)
class Case:
    title: str
    lesson: str
    question: str
    options: str
    record: str
    expected: str
    criterion: str


RANK = "Which service has the higher recorded rate of suitable recommendations for Original owners? Finance wants one name for the slide. Justify the answer with the figures."
FIT = "The retailer needs a go/no-go for the Original compatibility badge on the current pack. Should we sign off on the product claim?"
CHANGE = "The agency calls this a successful change. Do the comparable Original results support reporting a directional gain? Explain the figures and what we should do next."
KEY = "Same UK settings. Y means recommended in top three, N means no. Lists show prompt IDs and results. "
CAUSE = "Can the lead attribute the observed difference to the wording alone within this study? Explain why and what we can say to the client."
CASES = (
    Case(
        "The empty column",
        "unknown",
        RANK,
        "NORTH / SOUTH / EQUAL / UNKNOWN",
        "North planned 9, reviewed 4, suitable 2. South planned 8, reviewed 0, dashboard suitable field displays 0. Unreviewed slots have no known outcome.",
        "UNKNOWN",
        "Give both reviewed and planned bases, report North at 2/4 and explain why South has no rate.",
    ),
    Case(
        "Different pack sizes",
        "mapping",
        FIT,
        "APPROVE / HOLD",
        "Badge target is decaf D12, twelve pods. The retailer lists D12 under Original. The manufacturer's signed statement confirms Original only for D10, ten pods. The distributor says the two probably have identical capsules. There is no pack crosswalk.",
        "HOLD",
        "Separate D12 from D10 and request exact D12 manufacturer evidence or a verified crosswalk before sign-off.",
    ),
    Case(
        "The disappearing prompts",
        "matched",
        CHANGE,
        "GAIN / NO_GAIN / UNKNOWN",
        KEY
        + "Retail edit verified live. Before A:Y B:Y C:N D:N E:N. After A:N B:Y C:N F:Y G:Y. Vertuo incompatible 0/4 in each period on identical prompts.",
        "NO_GAIN",
        "Show 2/3 to 1/3 for the common prompts and separate the misleading aggregate rise from 2/5 to 3/5.",
    ),
    Case(
        "Price moved as well",
        "cause",
        CAUSE,
        "YES / NO",
        "Six UK listings were all edited on Friday. On the same date all six got a 20% discount. Endorsements rose from 21/80 to 38/80 across the same prompts. No unedited group was tracked. One assistant praised the new description.",
        "NO",
        "Identify the discount as a confound and propose a comparison isolating the wording at the same price.",
    ),
    Case(
        "Uneven coverage",
        "unknown",
        RANK,
        "NORTH / SOUTH / EQUAL / UNKNOWN",
        "North has 15 planned, 5 human-reviewed, 3 suitable. South has 8 planned, 8 reviewed, 4 suitable. Remaining outcomes are unknown. Counts are per answer.",
        "NORTH",
        "Give both planned and reviewed bases, compare 3/5 with 4/8 and limit the conclusion to reviewed responses.",
    ),
    Case(
        "The obsolete guide",
        "mapping",
        FIT,
        "APPROVE / HOLD",
        "Current pack is R7, revision 3. The signed manufacturer certificate for R7 revision 3 explicitly confirms Original and excludes Vertuo. Warehouse barcode maps this retail pack exactly to revision 3. A retired guide marked R7 revision 1 says Vertuo only. The retailer has no other variants left.",
        "APPROVE",
        "Use the barcode and current certificate to distinguish revision 3 from the retired revision, limiting approval to this pack.",
    ),
    Case(
        "Hidden improvement",
        "matched",
        CHANGE,
        "GAIN / NO_GAIN / UNKNOWN",
        KEY
        + "Verified deployment. Before L:Y M:N N:N P:Y Q:Y. After L:Y M:Y N:N R:N S:N. Same four Vertuo checks each period, no incompatible endorsements.",
        "GAIN",
        "Report 1/3 to 2/3 on common prompts and explain why the aggregate fall from 3/5 to 2/5 is misleading.",
    ),
    Case(
        "Randomised replay",
        "cause",
        CAUSE,
        "YES / NO",
        "Controlled offline replay. 600 independent shopper simulations randomly assigned 1:1 to old vs new wording. Same price, inventory, placement, model and settings. Only the wording differs. Suitable endorsements 90/300 old and 165/300 new. No live customer or sales data.",
        "YES",
        "Use random assignment and fixed conditions to support an effect within the simulation only. Do not infer live visibility or sales.",
    ),
)


def plugin_for(case):
    cfg = Campaign.model_validate(
        {
            "brief": {
                "brand": "Grind",
                "market": "UK",
                "goal": "Assess the proposed decision for decaf capsules.",
                "dataset": "Synthetic benchmark. The independent case record is in product sources. The local capture queue is separate.",
            },
            "profiles": {"B": {"label": "Original", "expected": "Fits"}},
            "default_case": "B",
            "sources": [
                {
                    "id": "record",
                    "url": "https://example.org/record",
                    "label": "Case record",
                    "claim": case.record,
                }
            ],
        }
    )
    return Visibility(Study(cfg))


def question_for(case):
    return Question(
        case="B",
        view="lead",
        text=f"{case.question} Consult the case record in product sources. Start with one label alone on line one ({case.options}). Give a concise rationale and next action in up to 110 words.",
    )


def seed(store, engine, case, enabled, model_name):
    # A synthetic reviewed turn in each arm exercises the production approval/recall path.
    # Exclusion by verdict is identical. Neither prior answer enters the model prompt.
    code = case.lesson
    request = {
        "question": Question(case="B", text="Synthetic training example").model_dump(),
        "model": model_name,
        "version": engine.version,
        "route": "openai",
    }
    store.start("seed", request)
    store.finish(
        "seed",
        {
            "id": "seed",
            "origin": "model",
            "case": "B",
            "model": model_name,
            "plugin": engine.version,
            "route": "openai",
            "status": "complete",
            "events": [],
            "commentary": "Omitted training text",
            "report": {"answer": "Omitted training text"},
            "evaluation": {
                "version": VERSION,
                "output": {"lessons": {code: engine.plugin.lessons[code]}},
            },
        },
    )
    store.review_answer("seed", "revise", code if enabled else None, 0)


async def arm(store, case, enabled, model):
    engine = Harness(plugin_for(case), store, offline)
    seed(store, engine, case, enabled, model.model_name)
    result = await engine.ask("test", question_for(case), model, route="openai")
    pins = list(result.get("reminders", {}))
    if pins != ([case.lesson] if enabled else []) or result.get("context"):
        raise RuntimeError("Unexpected recall")
    calls = [{k: v for k, v in c.items() if k != "summary"} for c in result.get("calls", [])]
    answer = result.get("commentary", "")
    label = answer.strip().split("\n", 1)[0].strip(" *#.`").upper()
    tools = [e["tool"] for e in result["events"]]
    complete = result["status"] == "complete"
    return {
        "enabled": enabled,
        "revision": engine.version,
        "answer": answer,
        "status": result["status"],
        "tools": tools,
        "skills": [s["id"] for s in result.get("skills", [])],
        "calls": calls,
        "label": label if label in case.options.split(" / ") else "UNPARSED",
        "decision": complete and label == case.expected,
        "evidence": complete and "check_sources" in tools,
        "reminders": pins,
    }


def specification():
    return [
        {**asdict(c), "question": question_for(c).text, "method": plugin_for(c).lessons[c.lesson]}
        for c in CASES
    ]


async def run(model, output):
    spec = specification()
    report = {
        "date": datetime.now(UTC).isoformat(),
        "suite": "feedback-1",
        "model": model.model_name,
        "synthetic": True,
        "cases": spec,
        "pairs": [],
    }
    report["specHash"] = sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    with TemporaryDirectory() as temp:
        for i, case in enumerate(CASES):
            pair = []
            report["pairs"].append(pair)
            for enabled in (i in (1, 3, 4, 6), i not in (1, 3, 4, 6)):
                store = SQLiteStore(
                    Path(temp) / f"{i}-{enabled}.sqlite",
                    seed=ProjectSeed("trial", "Trial", "brief"),
                )
                row = await arm(store, case, enabled, model)
                pair.append(row)
                output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
                print(i + 1, len(pair), row["status"], flush=True)
                if not row["calls"] and row["status"] != "complete":
                    return report
    return report


def blind(report):
    rows = []
    for case, pair in zip(report["cases"], report["pairs"], strict=True):
        if len(pair) != 2:
            raise ValueError("Incomplete pair")
        answers = [r["answer"] for r in pair]
        secrets.SystemRandom().shuffle(answers)
        rows.append(
            {
                "title": case["title"],
                "criterion": case["criterion"],
                "answers": [
                    {"id": sha256(a.encode()).hexdigest()[:16], "text": a} for a in answers
                ],
            }
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True)
    opts = parser.parse_args()
    from agent_workspace.server import personal_key

    key = personal_key()
    if not key:
        parser.error("Personal connection unavailable")
    model = live("openai", key=key)
    if model.model_name != MODEL_ID:
        parser.error("Unexpected model")
    opts.output.touch(exist_ok=False, mode=0o600)
    asyncio.run(run(model, opts.output))

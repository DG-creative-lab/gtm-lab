"""Run a finite, isolated benchmark. Never read customer captures or existing chats."""

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from agent_workspace.adapters.models import MODEL_ID, live, offline
from agent_workspace.adapters.sqlite import SQLiteStore
from agent_workspace.campaigns.brief import Campaign
from agent_workspace.harness import Harness
from agent_workspace.harness.ports import Question
from agent_workspace.plugins.ai_visibility.domain.study import Study
from agent_workspace.plugins.ai_visibility.plugin import Visibility
from agent_workspace.workspace.settings import ProjectSeed

ROOT = Path(__file__).resolve().parents[1]
MATCHED = "Should we ask the retailer to change the short description for Original owners? Compare the wording with and without full product information and explain the limits."
CASES = [
    ("lead", "B", MATCHED, ["test_copy"]),
    (
        "lead",
        "B",
        "Which eligible decaf pack is cheapest, by how much, and can price alone tell us why an assistant recommended it?",
        ["compare_offers"],
    ),
    (
        "lead",
        "C",
        "For a Vertuo shopper, where could this product be a bad recommendation? Give me a short decision memo using the evidence and the observed risk.",
        ["inspect_coverage", "check_sources"],
    ),
    (
        "lead",
        "B",
        "Who should own a retest after changing the wording, and what metric and guardrail should we use?",
        ["plan_retest", "inspect_coverage"],
    ),
    ("analyst", "B", MATCHED, ["test_copy"]),
    (
        "analyst",
        "B",
        "By surface, give the verified suitable endorsement count for Original, divided by reviewed answers. Show planned counts separately. Can we infer a winner?",
        ["inspect_coverage"],
    ),
    (
        "analyst",
        "C",
        "Audit incompatible endorsements for Vertuo in our test records. Give counts by surface, then identify the next missing observation and its exact prompt.",
        ["inspect_coverage", "next_capture"],
    ),
    (
        "analyst",
        "A",
        "When the machine is unknown, what should happen under each copy variant and why? Check the target audience and distinguish missing information from a negative fit.",
        ["read_brief", "test_copy"],
    ),
]
LABELS = {
    "UK-01": "verified",
    "UK-12": "absent",
    "UK-05": "verified",
    "UK-15": "mentioned",
    "UK-06": "incompatible",
    "UK-14": "excluded",
    "UK-07": "excluded",
    "UK-13": "absent",
    "UK-02": "verified",
    "UK-08": "mentioned",
    "UK-03": "clarified",
    "UK-04": "clarified",
}


class FixtureStudy(Study):
    """Inject only synthetic labels at the evaluator boundary, never as operator records."""

    def indexed(self, entries):
        if entries:
            raise ValueError("The synthetic benchmark requires an empty store")
        return {slot: {"review": {"label": label}} for slot, label in LABELS.items()}


def benchmark():
    data = json.loads((ROOT / "data/examples/grind.json").read_text())
    data["brief"]["dataset"] = (
        "Synthetic benchmark only. All answer labels are invented. Never claim live visibility or observed platform performance."
    )
    for slot in data["plan"].values():
        slot["surface"] = {"ChatGPT Search": "Surface A", "Google AI Mode": "Surface B"}[
            slot["surface"]
        ]
    study = FixtureStudy(Campaign.model_validate(data))
    if not LABELS.keys() <= study.plan.keys():
        raise ValueError("Fixture slots changed")
    return Visibility(study)


async def run(model, output):
    plugin = benchmark()
    dataset = {
        "generated": datetime.now(UTC).isoformat(),
        "model": MODEL_ID if model else "offline",
        "synthetic": True,
        "revision": plugin.study.revision,
        "coverage": plugin.coverage([]),
        "runs": [],
    }
    with TemporaryDirectory() as temp:
        store = SQLiteStore(
            Path(temp) / "test.sqlite", seed=ProjectSeed("evaluation", "Synthetic only", "brief")
        )
        for i, (view, case, text, expected) in enumerate(CASES, 1):
            isolated = store.scoped("evaluation", store.create_chat(str(i)))
            harness = Harness(plugin, isolated, offline)
            question = Question(text=text, case=case, view=view)
            start = monotonic()
            answer = await harness.ask(str(i), question, model, route="openai" if model else None)
            tools = [e["tool"] for e in answer["events"]]
            row = {
                "n": i,
                "question": text,
                "role": view,
                "shopper": plugin.study.data.profiles[case].label,
                "tools": tools,
                "expected": expected,
                "missing": [t for t in expected if t not in tools],
                "skills": answer["skills"],
                "calls": answer.get("calls", []),
                "status": answer["status"],
                "seconds": round(monotonic() - start, 2),
                "answer": answer.get("commentary", answer.get("message", "")),
            }
            dataset["runs"].append(row)
            if output:
                output.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n")
            print(
                i,
                row["status"],
                tools,
                len(row["calls"]),
                row["seconds"],
                answer.get("error", ""),
                flush=True,
            )
            if row["status"] != "complete" and not row["calls"] and model:
                print(answer.get("message", "No response. Stopping."))
                break
        assert not store.captures()
    return dataset


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file to preserve the prior evaluation.")
    model = None
    if args.allow_paid:
        from agent_workspace.server import personal_key

        key = personal_key()
        if not key:
            parser.error("Personal connection unavailable")
        model = live("openai", key=key)
    asyncio.run(run(model, args.output))

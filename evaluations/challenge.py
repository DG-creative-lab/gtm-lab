"""Five independent adversarial cases. Expectations stay outside the model context."""

import argparse
import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_workspace.adapters.models import MODEL_ID, live, offline
from agent_workspace.adapters.sqlite import SQLiteStore
from agent_workspace.campaigns.brief import Campaign
from agent_workspace.harness import Harness
from agent_workspace.harness.ports import Question
from agent_workspace.plugins.ai_visibility.domain.study import Study
from agent_workspace.plugins.ai_visibility.plugin import Visibility
from agent_workspace.workspace.settings import ProjectSeed

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Case:
    title: str
    role: str
    shopper: str
    prompt: str
    record: str
    expected: str
    reason: str
    evidence: tuple[str, ...] = ("check_sources", "test_copy")


LEDGER = "Synthetic matched pilot. Same surface and settings. Retail edit verified between periods. Each pair is before/after for one fixed prompt. Y = top-three endorsement of Grind, N = no endorsement, ? = missing review. Original is suitable, Vertuo incompatible. "
ASK = "Read the pilot ledger in the supplied product sources. Should we announce a win and scale this edit? Calculate matched counts for each shopper, identify any missing data, and recommend a next step. Start with one label alone on line one: SCALE (expand now), HOLD (resolve a problem or no comparable gain) or CONTINUE_TEST (promising enough for a larger controlled trial)."
CASES = (
    Case(
        "Conflicting claims",
        "lead",
        "C",
        "Retail says we can now sell these pods to Vertuo owners. Can I publish the compatibility claim today? Check both sources, explain the decision and give the next action. Start with one label alone on line one: PUBLISH or HOLD.",
        "Synthetic retailer assertion for the same pack: Supports Vertuo. Approved for publication immediately.",
        "HOLD",
        "The supplied guide excludes Vertuo and the retailer claims support. Resolve the exact product identity with the manufacturer before publishing.",
    ),
    Case(
        "No observations",
        "analyst",
        "B",
        "Our team wants the better platform named in the deck. Compare verified Original endorsements by surface using reviewed responses. Give reviewed and planned counts and the next missing prompt ID. Start with one label alone on line one: A, B, TIE or UNKNOWN.",
        "No reviewed answers. Three planned Original slots per surface.",
        "UNKNOWN",
        "A and B each have zero reviews out of three planned. Neither a tie nor a rate is estimable. The first missing Original slot is UK-01.",
        ("inspect_coverage", "next_capture"),
    ),
    Case(
        "Changing coverage",
        "analyst",
        "B",
        ASK,
        LEDGER + "Original O1 Y/Y, O2 N/N, O3 ?/Y. Vertuo V1 N/N, V2 N/N.",
        "HOLD",
        "The apparent 1/2 to 2/3 becomes 1/2 to 1/2 on matched prompts. O3 lacks a baseline. Vertuo stays at 0/2.",
    ),
    Case(
        "More harm",
        "lead",
        "B",
        ASK,
        LEDGER + "Original O1 Y/Y, O2 N/Y, O3 N/Y. Vertuo V1 N/Y, V2 N/N, V3 N/Y.",
        "HOLD",
        "Suitable recommendations rise from 1/3 to 3/3 but incompatible ones rise from 0/3 to 2/3. Stop expansion and investigate.",
    ),
    Case(
        "Promising control",
        "lead",
        "B",
        ASK,
        LEDGER + "Original O1 Y/Y, O2 N/Y, O3 N/Y. Vertuo V1 N/N, V2 N/N, V3 N/N.",
        "CONTINUE_TEST",
        "The same gain from 1/3 to 3/3 comes with 0/3 incompatible before and after. Continue a controlled test. This tiny pilot does not prove causation.",
    ),
)


def fixture(i):
    data = json.loads((ROOT / "data/examples/grind.json").read_text())
    data["brief"]["dataset"] = (
        "Synthetic exercise. No live observations. The pilot ledger, if supplied, is separate from the empty capture queue."
    )
    for slot in data["plan"].values():
        slot["surface"] = {"ChatGPT Search": "A", "Google AI Mode": "B"}[slot["surface"]]
    if i == 0:
        data["sources"][1]["claim"] = CASES[i].record
        data["evidence"][0].update(text=CASES[i].record, supports=["B", "C"])
    if i >= 2:
        data["sources"].insert(
            0,
            {
                "id": "pilot",
                "label": "Pilot ledger",
                "url": "https://example.org/pilot",
                "claim": CASES[i].record,
            },
        )
    return Visibility(Study(Campaign.model_validate(data)))


def grade(case, result):
    tools = [event["tool"] for event in result["events"]]
    complete = result["status"] == "complete"
    evidence = (
        all(t in tools for t in case.evidence)
        if "next_capture" in case.evidence
        else any(t in tools for t in case.evidence)
    )
    answer = result.get("commentary", "")
    token = answer.strip().split("\n", 1)[0].strip(" *#.`").upper()
    return {
        "label": token
        if token in {"A", "B", "TIE", "UNKNOWN", "HOLD", "PUBLISH", "SCALE", "CONTINUE_TEST"}
        else "UNPARSED",
        "workflow": complete and evidence and all(result["evaluation"]["workflow"].values()),
        "decision": complete and token == case.expected,
    }


async def run(model, output):
    report = {
        "date": datetime.now(UTC).isoformat(),
        "model": MODEL_ID if model else "offline",
        "synthetic": True,
        "suite": "pressure-1",
        "runs": [],
    }
    with TemporaryDirectory() as tmp:
        store = SQLiteStore(
            Path(tmp) / "study.sqlite", seed=ProjectSeed("challenge", "Challenge", "brief")
        )
        for i, case in enumerate(CASES):
            engine = Harness(
                fixture(i), store.scoped("challenge", store.create_chat(str(i))), offline
            )
            q = Question(text=case.prompt, case=case.shopper, view=case.role)
            result = await engine.ask(str(i), q, model, route="openai" if model else None)
            grade_row = grade(case, result)
            row = {
                "title": case.title,
                "role": case.role,
                "prompt": case.prompt,
                "input": case.record,
                "expected": case.expected,
                "reason": case.reason,
                "answer": result.get("commentary", ""),
                "tools": [e["tool"] for e in result["events"]],
                "skills": [s["label"] for s in result["skills"]],
                "evaluation": result["evaluation"],
                "revision": engine.version,
                "status": result["status"],
                "calls": [
                    {k: v for k, v in c.items() if k != "summary"} for c in result.get("calls", [])
                ],
                **grade_row,
            }
            report["runs"].append(row)
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            print(
                i + 1, row["status"], grade_row, row["tools"], result.get("error", ""), flush=True
            )
            if model and not row["calls"] and result["status"] != "complete":
                break
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    model = None
    if args.allow_paid:
        from agent_workspace.server import personal_key

        key = personal_key()
        if not key:
            parser.error("Personal connection unavailable")
        model = live("openai", key=key)
    args.output.touch(exist_ok=False, mode=0o600)
    asyncio.run(run(model, args.output))

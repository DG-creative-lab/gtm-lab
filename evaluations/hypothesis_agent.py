"""One read-only exercise. No campaign proposals, web tools or expected labels reach the model."""

import argparse
import asyncio
import json
from hashlib import sha256
from pathlib import Path

from pydantic import Field
from pydantic_ai import Agent, Tool, UsageLimits

from gtm_lab.contracts import Text, Value
from gtm_lab.harness.activity import activity_hook

CASE = Path(__file__).with_name("hypothesis_case.json")
SKILL = """Act as an ecommerce experiment analyst. Call read_case once. Use only its facts. Return three distinct falsifiable hypotheses in the order you would investigate them. Cite the supporting fact letters on each. For each give a rival explanation, one controlled comparison, a measurable outcome with denominator, a result that would weaken the prediction, and a harm check. Explain why each deserves its priority, how strong the evidence is, and what would change the order. Prefer cheap discriminating checks before interventions. Keep outcomes distinct, respect missing evidence and permissions, and avoid claims about hidden platform behaviour. No execution. Use concise UK English for a client. One short sentence per field. Avoid semicolons and headings within fields."""


class Idea(Value):
    title: str = Field(min_length=5, max_length=120)
    evidence: list[str] = Field(min_length=1, max_length=8)
    prediction: Text
    rival: Text
    comparison: Text
    metric: Text
    refutation: Text
    safeguard: Text
    priority: Text


class Plan(Value):
    ideas: list[Idea] = Field(min_length=3, max_length=3)
    reconsider: Text


async def generate(model):
    calls = []
    raw = CASE.read_bytes()
    case = json.loads(raw)
    reads = []

    def read_case() -> dict:
        """Read the labelled observations and scope of the UK decaf study."""
        if reads:
            return {"error": "Case already supplied"}
        reads.append("read_case")
        return case["facts"]

    run = {
        "case": sha256(raw).hexdigest(),
        "skill": sha256(SKILL.encode()).hexdigest(),
        "calls": calls,
        "reads": reads,
        "status": "incomplete",
        "model": model.model_name,
    }
    analyst = Agent(
        model,
        instructions=SKILL,
        tools=[Tool(read_case, sequential=True)],
        output_type=Plan,
        retries=0,
        capabilities=[activity_hook(calls, None)],
        model_settings={"max_tokens": 3200, "max_retries": 0, "parallel_tool_calls": False},
    )
    try:
        result = await analyst.run(
            case["brief"], usage_limits=UsageLimits(request_limit=3, tool_calls_limit=2), timeout=90
        )
        run["plan"] = result.output.model_dump()
        if reads:
            run["status"] = "complete"
    except Exception as exc:  # noqa: BLE001
        run["error"] = type(exc).__name__
    return run


def main():
    from gtm_lab.adapters.models import live
    from gtm_lab.server import personal_key

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", required=True, action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    key = personal_key()
    if not key:
        parser.error("No personal connection")
    with args.output.open("x") as out:
        run = asyncio.run(generate(live("openai", key=key)))
        json.dump(run, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(run["status"], len(run["calls"]), run.get("error"))


if __name__ == "__main__":
    main()

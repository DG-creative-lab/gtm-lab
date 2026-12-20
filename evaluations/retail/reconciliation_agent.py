"""Read-only agent exercise on saved UK coffee evidence. No web tools or campaign writes."""

import argparse
import asyncio
import json
from hashlib import sha256
from pathlib import Path

from pydantic import Field
from pydantic_ai import Agent, Tool, UsageLimits

from gtm_lab.contracts import Key, Value
from gtm_lab.harness.activity import activity_hook

from . import compatibility
from .public_product import host
from .reconciliation import Action, Evidence, current

SKILL = Path(__file__).with_name("RECONCILIATION.md")


class Proposal(Value):
    id: Key
    action: Action
    price: int | None = Field(strict=True, gt=0)
    home: bool
    machine_sources: list[Key] = Field(max_length=6)
    peers: list[Key] = Field(max_length=12)


class Review(Value):
    proposals: list[Proposal] = Field(max_length=24)


def inspect(evidence: Evidence, keys):
    """Expose original fields only. The verifier and expected actions stay outside the prompt."""
    listings = []
    for key in keys:
        item = evidence.listings[key]
        listings.append(
            {
                **item.model_dump(mode="json", exclude={"digest", "url", "observed"}),
                "seller": host(item.url),
                "fresh": current(item.observed, evidence.at),
            }
        )
    refs = []
    for r in evidence.references.values():
        if r.target in keys:
            route = compatibility.ROUTES[evidence.listings[r.target].gtin]
            refs.append(
                {
                    **r.model_dump(mode="json", exclude={"digest", "source", "observed"}),
                    "role": route.kind,
                    "fresh": current(r.observed, evidence.at),
                }
            )
    return {"listings": listings, "guidance": refs}


async def investigate(model, evidence, keys, brief):
    calls = []
    reads = []
    if len(keys) != len(set(keys)) or not set(keys) <= evidence.listings.keys():
        raise ValueError("Unknown or duplicate target")

    def inspect_evidence() -> dict:
        """Read all requested seller observations and secondary checks in one batch."""
        if reads:
            return {"error": "Already supplied"}
        reads.extend(keys)
        return inspect(evidence, keys)

    skill = SKILL.read_text()
    analyst = Agent(
        model,
        instructions=skill,
        output_type=Review,
        retries=0,
        tools=[Tool(inspect_evidence, sequential=True)],
        capabilities=[activity_hook(calls, None)],
        model_settings={"parallel_tool_calls": False, "max_tokens": 2700, "max_retries": 0},
    )
    run = {
        "status": "incomplete",
        "model": model.model_name,
        "calls": calls,
        "skill": sha256(skill.encode()).hexdigest(),
        "reads": reads,
        "proposals": [],
    }
    try:
        result = await analyst.run(
            json.dumps({"brief": brief, "targets": keys}),
            usage_limits=UsageLimits(request_limit=3, tool_calls_limit=2),
            timeout=80,
        )
        run["proposals"] = result.output.model_dump()["proposals"]
        if reads == keys:
            run["status"] = "complete"
    except Exception as exc:  # noqa: BLE001
        run["error"] = type(exc).__name__
    return run


def main():
    from gtm_lab.adapters.models import live
    from gtm_lab.server import personal_key

    from .reconciliation_study import CASES, snapshot

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", required=True, action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    key = personal_key()
    if not key:
        parser.error("Personal connection unavailable")
    evidence, brief = snapshot()
    with args.output.open("x") as out:
        record = asyncio.run(investigate(live("openai", key=key), evidence, CASES, brief))
        json.dump(record, out, indent=2, ensure_ascii=False)
        out.write("\n")
    print(record["status"], len(record["calls"]), len(record["proposals"]), record.get("error"))


if __name__ == "__main__":
    main()

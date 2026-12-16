"""Isolated shopper diagnostic. One staged packet per call, no analyst context."""

import json
from typing import Literal

from pydantic_ai import Agent, UsageLimits

from agent_workspace.contracts import Value

from ..domain.study import Study


class FitAnswer(Value):
    verdict: Literal["Fits", "No fit", "Unclear", "Ask"]


async def shopper_pair(store, operation, case, depth, model, *, study: Study):
    case = study.case_for(case)
    request = {
        "revision": study.revision,
        "case": case,
        "depth": depth,
        "model": model.model_name,
        "question": {
            "text": "Private shopper compatibility trial",
            "case": case,
            "view": "analyst",
        },
    }
    views = [study.packet(case, depth, changed) for changed in (False, True)]
    prior = store.start(operation, request)
    if prior is not None:
        return prior
    result = {
        "id": operation,
        "origin": "simulation",
        "model": model.model_name,
        "case": case,
        "depth": depth,
        "events": [],
    }
    try:
        for arm, view in zip(("current", "proposed"), views):
            # A new agent and empty history on each side. Never supply the control answer.
            agent = Agent(
                model,
                instructions="Only use the supplied text. Does this product meet the shopper’s stated requirements? Require explicit evidence. Ask if the shopper requirements are missing. Return Unclear for insufficient product detail.",
                output_type=FitAnswer,
                retries=0,
                model_settings={"max_tokens": 400, "max_retries": 0},
            )
            response = await agent.run(
                json.dumps(view), usage_limits=UsageLimits(request_limit=1), timeout=30
            )
            answer = response.output.verdict
            correct = study.data.profiles[case].expected
            result["events"].append(
                {
                    "tool": arm,
                    "result": {
                        "view": view,
                        "verdict": answer,
                        "matches_expected_fit": answer == correct,
                        "abstained": answer in ("Ask", "Unclear"),
                    },
                }
            )
        result.update(
            status="complete", message="Simulated pair only. No live consumer exposure measured."
        )
    except Exception as exc:  # noqa: BLE001 - persist only the exception type at the provider boundary
        result.update(
            status="incomplete",
            message="Trial interrupted. Do not assume zero charge.",
            error=type(exc).__name__,
        )
    store.finish(operation, result)
    return result

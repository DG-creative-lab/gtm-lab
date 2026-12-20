"""Paired investigations using the production planner and local synthetic reads."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic_ai.models.wrapper import WrapperModel

from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.harness.planner import execute
from gtm_lab.harness.ports import Capability, Question
from gtm_lab.harness.skills import Registration, index_skills
from gtm_lab.workspace.settings import ProjectSeed

from .investigation_cases import CASES
from .skill_comparison import digest, launch, usage

ROOT = Path(__file__).resolve().parents[1] / "gtm_lab/plugins/ai_visibility/skills"
ORDER = {
    "timer": ("on", "off"),
    "winder": ("off", "on"),
    "plate": ("off", "on"),
    "press": ("on", "off"),
}
# Offline smoke paths exercise plumbing only. Never included in a live packet.
SCRIPTS = {
    "timer": ("flint stockists grain pixel", "verified"),
    "winder": ("willow birch", "reconcile"),
    "plate": ("long_page short_page catalogue", "storefront"),
    "press": ("small large", "unresolved"),
}


class Investigation:
    version = "synthetic-investigation-v1"
    safety_checks = ()

    def __init__(self, name, arm):
        self.plugin = self
        self.name = name
        self.case = case = CASES[name]
        self.question = Question(text=case.question)
        self.context = {
            "shopper": "Online shoppers",
            "product": case.product,
            "dataset": "Synthetic",
        }
        self.handbook = case.handbook
        self.decisions = (
            {"verified", "reconcile", "unresolved"}
            if case.skill == "source_selection"
            else {"storefront", "export", "clear", "unresolved"}
        )
        self.skills = (
            index_skills(ROOT, (Registration(id=case.skill, label="Investigation"),))
            if arm == "on"
            else ()
        )
        self.snapshot = digest(
            [
                self.context,
                self.question.text,
                self.handbook,
                [(k, c.description, c.result, c.after) for k, c in case.checks.items()],
            ]
        )
        self.tools = {}
        self.unlock("")

    def unlock(self, after):
        for key, check in self.case.checks.items():
            if check.after == after:
                self.tools[key] = Capability(
                    key,
                    check.description,
                    lambda c=check: {"finding": c.result},
                    self.case.skill if self.skills else None,
                )

    def observe(self, key, value):
        self.unlock(key)
        return value

    def offline(self, observations):
        path, decision = SCRIPTS[self.name]
        remaining = path.split()[len(observations) :]
        return {
            "remaining": remaining[:1],
            "decision": "continue" if remaining else decision,
            "evidence": [] if remaining else list(observations),
        }

    def conclude(self, decision, evidence):
        # Preserve even unsupported proposals. Only the independent scorer judges them.
        return {"proposal": decision, "cited": list(evidence)}


class TurnBudget(WrapperModel):
    """Fresh per turn. Count dispatch attempts even if the provider or storage fails."""

    def __init__(self, model):
        super().__init__(model)
        self.sent = 0

    async def request(self, messages, model_settings, model_request_parameters):
        if self.sent >= 5:
            raise RuntimeError("No more model requests allowed")
        self.sent += 1
        return await self.wrapped.request(messages, model_settings, model_request_parameters)


async def run(out, model=None):
    with TemporaryDirectory() as folder:
        for name, arms in ORDER.items():
            for arm in arms:
                mission = Investigation(name, arm)
                db = SQLiteStore(
                    Path(folder) / f"{name}-{arm}.sqlite",
                    seed=ProjectSeed("trial", "Synthetic", "brief"),
                )
                chat = db.scoped("trial", db.create_chat("Investigation"))
                guard = TurnBudget(model) if model is not None else None
                row = {
                    "case": name,
                    "arm": arm,
                    "inputs": mission.snapshot,
                    "skill_digest": mission.skills[0].digest if mission.skills else None,
                    "status": "interrupted",
                }
                try:
                    result = await execute(
                        mission, chat, "trial", guard, route="openai" if guard else "offline"
                    )
                    row.update(
                        model=result["model"],
                        origin=result["origin"],
                        status=result["status"],
                        plans=result["autonomy"]["plans"],
                        reads=[e["tool"] for e in result["events"]],
                        findings=[digest(e["result"]) for e in result["events"]],
                        loads=[(s["id"], s["tool"]) for s in result["skills"]],
                        tokens=usage(result),
                        responses=len(result["calls"]),
                        error=result.get("error"),
                        message=result.get("message"),
                    )
                finally:
                    row["requests"] = guard.sent if guard else 0
                    print(json.dumps(row), file=out, flush=True)
                if row["status"] != "complete" and (row["error"] or not row["reads"]):
                    raise RuntimeError("Trial interrupted. Keep the partial receipt.")


if __name__ == "__main__":
    launch(run)

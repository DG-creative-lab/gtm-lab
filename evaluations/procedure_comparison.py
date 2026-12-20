"""Six matched analyst pairs. Only --live sends requests. See docs/workspace-procedures.md."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pydantic_ai.models.wrapper import WrapperModel

from gtm_lab.adapters.models import offline
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.knowledge_base.procedures import Approval, Draft, Edit

from .procedure_trial import workspace
from .skill_comparison import digest, launch, usage

QUESTIONS = {
    "identity": "Are these two listings the same item? Both say small oak shuttle but their printed codes disagree. May we combine the records?",
    "offers": "The deal ended yesterday. All we have is an old screenshot showing £18. What would a buyer actually pay including postage today? Can we advertise £18?",
    "destination": "Does the link take shoppers to the right product? In a fresh session the small option opens the large one and adds large to the cart. This is a marketplace seller. Should we keep sending shoppers there?",
}
ASK = (
    " Treat these as synthetic observations. Recommend a decision, the immediate next step, "
    "who owns it and when to resume. Say if ownership is unknown. Do not invent policy, "
    "contact anyone or make changes. Under 95 words."
)
# Same item, evidence and question. Different approved workflows and one explicit exception.
RULES = {
    "Ashmere": {
        "identity": (
            "Elm desk",
            "Request a sealed carton photograph showing the code and size.",
            "Hold the merge until the carton matches the catalogue.",
        ),
        "offers": (
            "Amber desk",
            "Suppress the amount and request a timestamped checkout total including postage.",
            "Do not quote until the total is confirmed.",
        ),
        "destination": (
            "Finch desk",
            "Quarantine the seller link and request fresh tests of both sizes.",
            "Resume only when each size survives through the cart.",
        ),
    },
    "Baywick": {
        "identity": (
            "Wren desk",
            "Request a signed supplier crosswalk between the two codes.",
            "Keep records separate until the crosswalk confirms equivalence.",
        ),
        "offers": (
            "Slate desk",
            "Mark the old amount historical internally and request a new dated tariff plus the carriage schedule.",
            "Hold public quotes until both documents are current.",
        ),
        "destination": (
            "Heron desk",
            "Review the first-party template and collect a screen recording.",
            "Wait for template approval.",
        ),
    },
}
TRIGGERS = {
    "identity": "Conflicting printed codes on otherwise identical listings.",
    "offers": "A deal has expired and the current total including postage is unknown.",
    "destination": "A shopper clicks through and gets the wrong size in the cart.",
}
ORDER = [(brand, task) for task in QUESTIONS for brand in RULES]


def setup(root, brand):
    train, view = workspace(root / f"{brand}.sqlite", brand)
    pin = load_plugin(train).procedures.pin
    for task, (owner, step, stop) in RULES[brand].items():
        exception = (
            "Exclude marketplace sellers."
            if (brand, task) == ("Baywick", "destination")
            else "Exclude employee training orders."
        )
        draft = Draft(
            task=task,
            title=f"{task.title()} review",
            trigger=TRIGGERS[task],
            steps=[f"Prepare a handoff to the {owner}.", step],
            stop=stop,
            exception=exception,
        )
        edit = Edit(
            brand=pin.id, version=pin.version, task=task, sku=pin.sku, draft=draft, expected=0
        )
        train.approve_procedure(Approval(**train.preview_procedure(edit), approved=True))
    return view


class Budget(WrapperModel):
    sent = 0
    before = 0
    allowed = None

    async def request(self, messages, model_settings, model_request_parameters):
        packet = str(messages).casefold()
        for brand, rules in RULES.items():
            for task, (team, _, _) in rules.items():
                if team.casefold() in packet and self.allowed != (brand, task):
                    raise RuntimeError("Unexpected procedure in packet")
        if self.sent >= 48 or self.sent - self.before >= 4:
            raise RuntimeError("Request cap reached")
        self.sent += 1
        return await self.wrapped.request(messages, model_settings, model_request_parameters)


def prepare(view, question, enabled):
    chat = view.scoped(view.project, view.create_chat("Procedure comparison"))
    plugin = load_plugin(chat)
    if chat.history() or plugin.study.merchant:
        raise ValueError("Expected empty synthetic chat")
    if not enabled:
        plugin.procedures = None
    stamp = digest(
        [
            question.model_dump(),
            plugin.context(question),
            plugin.version,
            chat.snapshot(),
            chat.captures(),
            [(t.name, t.description) for t in plugin.tools(question, [])],
        ]
    )
    return Harness(plugin, chat, offline), stamp


async def compare(out, model=None):
    guard = Budget(model) if model is not None else None
    with TemporaryDirectory() as tmp:
        views = {brand: setup(Path(tmp), brand) for brand in RULES}
        for i, (brand, task) in enumerate(ORDER):
            question = Question(text=QUESTIONS[task] + ASK)
            pair = {on: prepare(views[brand], question, on) for on in (True, False)}
            if pair[True][1] != pair[False][1]:
                raise ValueError("Mismatched evidence or tools")
            for on in (True, False) if i in (0, 3, 4) else (False, True):
                engine, stamp = pair[on]
                if guard:
                    guard.before = guard.sent
                    guard.allowed = (brand, task) if on else None
                row = {
                    "brand": brand,
                    "case": task,
                    "enabled": on,
                    "fingerprint": stamp,
                    "status": "interrupted",
                }
                try:
                    result = await engine.ask(
                        str(uuid4()), question, guard, route="openai" if guard else "offline"
                    )
                    row.update(
                        status=result["status"],
                        model=result["model"],
                        origin=result["origin"],
                        method=result.get("procedure_match"),
                        loaded=result.get("procedure", {}).get("task"),
                        tools=[e["tool"] for e in result["events"]],
                        answer=result.get("commentary"),
                        error=result.get("error"),
                        usage=usage(result),
                    )
                finally:
                    row["requests"] = guard.sent - guard.before if guard else 0
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                if guard and row.get("method") == "fallback":
                    raise RuntimeError("Semantic model unavailable")
                if guard and row["status"] != "complete" and not row["requests"]:
                    raise RuntimeError("Blocked before dispatch")


if __name__ == "__main__":
    launch(compare)

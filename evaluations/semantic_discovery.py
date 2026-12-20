"""Synthetic, labelled retrieval comparison. No model API, web search or real client data."""

import asyncio
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.bootstrap import load_plugin
from gtm_lab.knowledge_base.procedures import Approval, Draft, Edit
from gtm_lab.plugins.ai_visibility.procedure_tasks import TOPICS, VERSION

from .knowledge_trial import ask
from .procedure_trial import workspace

# The same fictional retailer has all five procedures. No examples are added to the search index.
RULES = {
    "identity": (
        "Catalogue duplicates",
        "When two shops may describe the same item under different names.",
        "Exclude mixed bundles and gift sets.",
    ),
    "destination": (
        "Checkout handoff",
        "When a click from a seller sends someone to the wrong variation.",
        "Exclude shoppers who changed their own selection.",
    ),
    "offers": (
        "Consumer totals",
        "Check the final cost of getting an item to a home address.",
        "Exclude wholesale customers buying in bulk.",
    ),
    "visibility": (
        "Brand presence",
        "Measure inclusion in AI shopping answers against other brands.",
        "Exclude paid advertising campaigns.",
    ),
    "research": (
        "Follow-up checks",
        "When deciding which missing facts to verify next.",
        "Exclude closed investigations.",
    ),
}

# Expected outcome fixed before replay. 'clarify' requires exactly the two relevant choices.
CASES = [
    ("identity", "A shop calls it Slim and another calls it Narrow. Can we combine the records?"),
    ("identity", "Could both of these catalogue entries be duplicates?"),
    (
        "destination",
        "I chose the blue one but clicking through put the red one in my cart. What happened?",
    ),
    ("destination", "Does the retailer link open the option the customer chose?"),
    ("offers", "How much would it cost to get this sent to my house?"),
    ("offers", "Is the deal still running or was it over yesterday?"),
    ("visibility", "Which competitors show up more often than us in AI answers?"),
    ("visibility", "Do chatbots suggest our range to first-time shoppers?"),
    ("research", "We have several unknowns. What should we verify first?"),
    ("research", "Where should the team look for more proof next?"),
    ("identity", "Is the GTIN consistent?"),
    ("offers", "Compare delivery fees."),
    ("none", "How do I invite my colleague to the workspace?"),
    ("none", "Write a thank you letter to our designers."),
    ("none", "This is for wholesale customers buying in bulk. What price applies?"),
    ("none", "Look at rankings in paid advertising campaigns."),
    ("clarify", "Check the barcode and the price before we proceed."),
    ("clarify", "Can you check the landing page and visibility?"),
]


def approve(view, task):
    pin = load_plugin(view).study.data.library
    title, trigger, exception = RULES[task]
    draft = Draft(
        task=task,
        title=title,
        trigger=trigger,
        exception=exception,
        steps=[f"Review with the {task} desk."],
        stop="Pause for human review.",
    )
    edit = Edit(brand=pin.id, version=pin.version, sku=pin.sku, task=task, draft=draft, expected=0)
    view.approve_procedure(Approval(**view.preview_procedure(edit), approved=True))
    return edit


async def run():
    with TemporaryDirectory() as tmp:
        train, test = workspace(Path(tmp) / "trial.sqlite", "Oakmere")
        for task in RULES:
            approve(train, task)
        rows = []
        for expected, text in CASES:
            matches = [
                k for k, pattern in TOPICS.items() if re.search(pattern, text, re.IGNORECASE)
            ]
            result = await ask(test, text)
            if result["status"] != "complete" and not result.get("procedure_choices"):
                raise RuntimeError("Unexpected incomplete chat turn")
            method = result.get("procedure_match")
            if method == "fallback":
                raise RuntimeError("Run make semantic-model before the comparison.")
            selected = result.get("procedure", {}).get("task", "none")
            if choices := result.get("procedure_choices"):
                selected = (
                    "clarify" if {c["task"] for c in choices} == set(matches) else "wrong choices"
                )
            rows.append(
                {
                    "question": text,
                    "expected": expected,
                    "keyword": next(iter(matches), "none"),
                    "discovery": selected,
                    "method": method or "clarify",
                }
            )
        return {
            "version": VERSION,
            "correct": {
                key: sum(r[key] == r["expected"] for r in rows) for key in ("keyword", "discovery")
            },
            "cases": rows,
        }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))

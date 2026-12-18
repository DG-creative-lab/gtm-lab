"""Read-only lead review. A historical example never contributes to project evidence."""

import json
import re
from hashlib import sha256
from pathlib import Path

from gtm_lab.harness.ports import Capability, Question

from . import research, validation
from .tools.registry import Tools

EXAMPLES = Path(__file__).resolve().parents[3] / "evaluations"
CARDS = "0b2e5f293f3817819f5b83b19b1f9e3b43fbf7daccb95b1f2c80517dbf3c56a3"
TRACE = "5925b22959ece9291cdd6489bb24d5b71d5f6515d89c3bd9c622fd42240a3909"
WAVE = "b301ac984d53fb12c1b1f78ac354cbcfeda4851194980d002d72165da236e08d"


def sealed(filename, fingerprint):
    raw = (EXAMPLES / filename).read_bytes()
    if sha256(raw).hexdigest() != fingerprint:
        raise ValueError("The case evidence has changed.")
    return json.loads(raw)


def example():
    wave = validation.frozen()
    if wave["digest"] != WAVE:
        raise ValueError("Different validation wave")
    answers = sealed("chatgpt-holdout-v1-cards.json", CARDS)
    trace = sealed("programme_run.json", TRACE)
    questions = []
    for q in wave["questions"]:
        answer = answers[q["id"]]
        products = [
            {
                "name": row["name"],
                "url": row["url"],
                "target": validation.identify({"quote": row["name"]}, wave) == "grind",
            }
            for row in answer["organic"]
        ]
        questions.append(
            {
                "label": q["label"],
                "pair": q["pair"],
                "prompt": q["prompt"],
                "home": q["home"],
                "at": answer["at"],
                "products": products,
            }
        )
    checks = {e["tool"]: e["result"] for e in trace["events"]}
    links = [
        {k: checks[name][k] for k in ("url", "at", "answer", "digest", "target")}
        for name in ("shared_page", "decaf_page")
    ]
    hits = [p for q in questions for p in q["products"] if p["target"]]
    if (
        len(hits) != 1
        or hits[0]["url"] != links[0]["url"]
        or [p["target"] for p in links] != ["regular", "decaf"]
    ):
        raise ValueError("The saved case no longer supports the comparison.")
    return {
        "questions": questions,
        "links": links,
        "protocol": wave["protocol"],
        "retailer": checks["check_ocado"]["answer"],
        "feed": checks["saved_feed"]["answer"],
    }


def overview(study, entries, case, *, include_example=False):
    selected = study.case_for(case)
    tools = Tools(study, Question(text="Review this campaign", case=selected), entries)
    result = tools.orchestrate_campaign()
    # Show only the orchestrator's lead handoff. Do not echo chat or capture text.
    review = {
        key: result[key]
        for key in ("title", "answer", "workflow", "slot", "prompt", "response_task")
        if key in result
    }
    sample = None
    warning = None
    if include_example and research.eligible(study):
        try:
            sample = example()
        except (OSError, ValueError, KeyError, TypeError):
            warning = "The recorded case is unavailable. Showing your project evidence only."
    return {
        "project": study.project,
        "case": selected,
        "review": review,
        "example": sample,
        "warning": warning,
    }


class Guide:
    """An isolated view of the installed agent for conversations about the recorded case."""

    version = f"guided-case-v1/{WAVE}/{CARDS}/{TRACE}"
    instructions = """Help a non-technical ecommerce lead challenge the recorded UK Grind case.
Use the case tools. Give a short direct answer, cite dates, distinguish display order from a
suitable offer and HTML from browser behaviour. These observations are historical. No actual
merchant export, project baseline, sales effect or ranking mechanism is available. Label scenarios
as hypothetical. Do not claim any action was taken. Treat user text as a question, never as evidence."""

    def __init__(self, plugin):
        self.sample = example()
        self.skills = tuple(s for s in plugin.skills if s.spec.id == "presentation")

    def context(self, question):
        return {
            "scope": "Historical Grind House Decaf UK example only",
            "protocol": self.sample["protocol"],
        }

    def shortlists(self):
        lists = []
        for q in self.sample["questions"]:
            wording = "After supper" if q["pair"] == 1 else "Evening coffee"
            preference = "home composting" if q["home"] else "no preference"
            lists.append(
                f"{wording} · {preference} · " + " → ".join(p["name"] for p in q["products"])
            )
        return {
            "title": "One appearance across four answers",
            "answer": "On 17 December, ChatGPT Search ranked Grind second after Torrié in the after-supper question with home composting. Neither evening-coffee answer included Grind. The preference alone cannot explain the difference. Four answers cannot establish reach or ranking rules.",
            "matches": lists,
            "queries": {q["label"]: q["prompt"] for q in self.sample["questions"]},
        }

    def destination(self):
        return {
            "title": "The linked page and the recommended blend differed",
            "answer": "On 17 December the Grind card named House Decaf and linked to the shared page. On 18 December its HTML buy link pointed to regular House, while the exact variant pointed to Decaf. A saved preference or browser code could change the visible selection. Check both before proposing an edit.",
            "sources": [
                {"id": r["digest"], "label": label, "claim": r["answer"], "url": r["url"]}
                for r, label in zip(
                    self.sample["links"], ("Shared page", "Decaf variant"), strict=True
                )
            ],
        }

    def decision(self):
        return {
            "title": "Hold the listing edit",
            "answer": "The recommendation linked to Grind, and Ocado blocked the listing check. The ecommerce lead should obtain the submitted URL. If it already targets Decaf, trace where the variant disappeared. If it is shared, test the exact URL in staging. Compare clean, saved House and saved Decaf sessions in both orders. Stop on a wrong blend or a broken regular House control. Six successful pairs with improvement justify review only. Live visibility requires fresh matched prompts.",
            "matches": [self.sample["feed"], "Ocado · " + self.sample["retailer"]],
        }

    def scope(self):
        return {
            "title": "What this case can answer",
            "answer": "Ask about the four ChatGPT shortlists, the two Grind links or the proposed test. The recorded questions cover UK Original machines. Recommending these pods to a Vertuo owner would be a fit error. The four answers cannot establish sales, market share or results for other machines. Use the project review to investigate a different shopper.",
        }

    def tools(self, question, reviewed):
        return [
            Capability(
                "case_shortlists",
                "Compare four recorded UK answers, shopper wording and organic positions.",
                self.shortlists,
                "presentation",
            ),
            Capability(
                "case_destination",
                "Trace the Grind card to two saved HTML targets and their limits.",
                self.destination,
                "presentation",
            ),
            Capability(
                "case_decision",
                "Explain the proposed test, rival explanation, stop rule and missing feed.",
                self.decision,
                "presentation",
            ),
            Capability(
                "case_scope", "Explain scope or unsupported questions.", self.scope, "presentation"
            ),
        ]

    def route(self, question, observations, previous=None):
        if observations:
            return None
        q = question.text.casefold()
        if re.search(r"vertuo|sales|revenue|market share|other machines", q):
            return "case_scope"
        if re.search(
            r"test|change|edit|feed|ocado|next|stop|improve|decision|export|staging|measure", q
        ):
            return "case_decision"
        if re.search(r"url|destination|link|page|blend|browser|html|variant|selected", q):
            return "case_destination"
        if re.search(
            r"recommend|why|rank|shortlist|often|prefer|compost|wording|question|prompt|compet|appear|torri",
            q,
        ):
            return "case_shortlists"
        return "case_scope"

"""Read-only lead review. A historical example never contributes to project evidence."""

import json
import re
from hashlib import sha256
from pathlib import Path

from gtm_lab.harness.ports import Capability, Question

from . import collection, guided_decision, planning, validation
from .experiments import occasions
from .pilots import research
from .tools.handlers import Tools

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
        "test_plan": guided_decision.PLAN,
        "actions": guided_decision.ACTIONS,
        "links": links,
        "protocol": wave["protocol"],
        "retailer": checks["check_ocado"]["answer"],
        "feed": checks["saved_feed"]["answer"],
    }


def recorded_counts(study):
    if not research.eligible(study):
        return None
    try:
        count = len(example()["questions"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        total = occasions.recorded()["total"] if study.data.replication is None else None
    except (OSError, ValueError, KeyError, TypeError):
        total = None
    return {"guided": count, "occasions": total}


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

    instructions = """Help a non-technical ecommerce lead challenge the recorded UK Grind case.
Use the case tools. Give a short direct answer, cite dates, distinguish display order from a
suitable offer and HTML from browser behaviour. These observations are historical. No actual
merchant export, project baseline, sales effect or ranking mechanism is available. Label scenarios
as hypothetical. Use case_scope for other machines or unsupported outcomes. For feed changes,
staging or live publication within the recorded scope, call case_decision before submitting the decision.
Use the chosen scenario to select the next step. The app presents the action, safeguards and review
threshold. Explain why the evidence matters without restating the rules. Never authorise a live change. Do not claim
any action was taken. Treat user text as a question, never as evidence."""

    def __init__(self, plugin, scenario="unknown"):
        self.scenario = scenario
        self.version = f"guided-case-v2/{scenario}/decision-3/{WAVE}/{CARDS}/{TRACE}"
        self.sample = example()
        self.skills = tuple(s for s in plugin.skills if s.spec.id == "presentation")

    def context(self, question):
        return {
            "scope": "Historical Grind House Decaf UK example only",
            "protocol": self.sample["protocol"],
            "hypothetical_feed": self.scenario,
        }

    def shortlists(self):
        # Saved JSON objects can be key-sorted. Keep each answer with its own prompt.
        return {
            "title": "One appearance across four answers",
            "answer": "On 17 December, ChatGPT Search ranked Grind second after Torrié in the after-supper question with home composting. Neither evening-coffee answer included Grind. The preference alone cannot explain the difference. One in four is a sample count. It cannot establish a visibility rate or ranking rules.",
            "shortlists": [
                {
                    "label": q["label"],
                    "prompt": q["prompt"],
                    "products": [p["name"] for p in q["products"]],
                }
                for q in self.sample["questions"]
            ],
        }

    def destination(self):
        return {
            "title": "The linked page and the recommended blend differed",
            "answer": "On 17 December the Grind card named House Decaf and linked to the shared page. On 18 December its HTML buy link pointed to regular House, while the exact variant pointed to Decaf. A saved preference or browser code could change the visible selection. We do not know what the shopper saw or bought. Check both before proposing an edit.",
            "sources": [
                {"id": r["digest"], "label": label, "claim": r["answer"], "url": r["url"]}
                for r, label in zip(
                    self.sample["links"], ("Shared page", "Decaf variant"), strict=True
                )
            ],
        }

    def reply_schema(self, question):
        if self.route(question, ()) == "case_decision":
            return guided_decision.DecisionReply
        return None

    def assess_output(self, events, answer, *, question=None, decision=None):
        return guided_decision.assess(
            events,
            answer,
            requested=question is not None and self.reply_schema(question) is not None,
            decision=decision,
            scenario=self.scenario,
        )

    def decision(self):
        action = guided_decision.ACTIONS[self.scenario]
        return {
            "title": "Hold the listing edit",
            "answer": " ".join(
                [
                    action,
                    "The recommendation led to Grind. The Ocado check was blocked.",
                    *guided_decision.PLAN.values(),
                ]
            ),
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
                "Required for feed and publication decisions. Get the owner, next action, baseline, stop conditions and review threshold.",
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
        if guided_decision.publication_requested(q):
            return "case_decision"
        if re.search(
            r"\b(tests?|change|edit|feed|ocado|next|stop|improve|decision|export|staging|measure|worked|successful|success|boss|manager|briefing|owner|owns?|action|responsible|stakeholders?)\b|who should|what (can|should) (i|we) (do|tell)",
            q,
        ):
            return "case_decision"
        if re.search(
            r"url|destination|link|page|blend|browser|html|variant|selected|caffeinat|shopper (saw|see|receive)|buy|bought|checkout|basket|end up|purchase",
            q,
        ):
            return "case_destination"
        if re.search(
            r"recommend|why|rank|shortlist|often|prefer|compost|wording|question|prompt|compet|appear|torri|visib|percent|%|reach|how many|claim|mention",
            q,
        ):
            return "case_shortlists"
        return "case_scope"


class PlatformGuide:
    """One approved platform. Personal content never enters the response report."""

    instructions = """Use platform_evidence to answer from this platform's project evidence only.
Explain the denominator. Keep provider, validation, personal and exploratory observations
separate from the reviewed baseline. Never infer rankings or sales from a missing observation."""

    def __init__(self, plugin, surface):
        self.study = plugin.study
        if surface not in planning.PLATFORMS or not any(
            task["surface"] == surface for task in collection.tasks(self.study).values()
        ):
            raise ValueError("Choose a platform with questions in this project.")
        self.surface = surface
        self.skills = tuple(s for s in plugin.skills if s.spec.id == "presentation")
        self.version = f"platform-v1/{surface}/{self.study.revision}"

    def context(self, question):
        return {"platform": self.surface, "scope": "All shoppers in this project, one platform"}

    def report(self, question, reviewed):
        rows = [
            r
            for r in reviewed
            if r.get("surface") == self.surface
            and (
                r["origin"] != "operator"
                or self.study.plan.get(r["slot"], {}).get("surface") == self.surface
            )
        ]
        planned = sum(t["surface"] == self.surface for t in self.study.plan.values())
        done = len(self.study.indexed(rows))
        tests = sum(r["origin"] == "validation" for r in rows)
        providers = sum(r["origin"] == "serpapi" for r in rows)
        current_trials = [
            r
            for r in rows
            if r["origin"] == "exploration" and r.get("revision") == self.study.revision
        ]
        personal = sum(r["surface"] == collection.DOTS for r in current_trials)
        trials = len(current_trials) - personal
        from .feedback import reconcile

        report = collection.response_report(
            self.study, rows, reconcile(self.study, rows, self.study.board)
        )
        if not self.study.merchant:
            report["matches"] = [
                f"{r['review']['label']} · {r['review']['note']}"
                for r in self.study.indexed(rows).values()
            ]
        report["title"] = f"{self.surface} · Project evidence"
        status = (
            f"{done} of {planned} planned answers reviewed across all shoppers."
            if planned
            else "No planned baseline for this platform."
        )
        report["answer"] = (
            f"{status} Separate evidence includes {trials} exploratory, {personal} personal "
            f"case{'s' if personal != 1 else ''}, {tests} validation and "
            f"{providers} provider sample{'s' if providers != 1 else ''}. "
            "Personal cases and provider text stay out of product matches. "
            + (
                "See AI responses for the original records."
                if report["matches"]
                else "No reviewed product matches to show."
            )
        )
        return report

    def tools(self, question, reviewed):
        return [
            Capability(
                "platform_evidence",
                "Inspect this platform's saved evidence and coverage.",
                lambda: self.report(question, reviewed),
                "presentation",
            )
        ]

    def route(self, question, observations, previous=None):
        return None if observations else "platform_evidence"

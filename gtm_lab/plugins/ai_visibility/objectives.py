"""Decompose an AI visibility brief into evidence-linked research questions."""

import re
from pathlib import Path
from typing import Literal

from pydantic import Field

from gtm_lab.contracts import Value
from gtm_lab.harness.planner import Move
from gtm_lab.harness.ports import Capability
from gtm_lab.harness.skills import Registration, index_skills

from . import identity, merchant
from .decisions import digest
from .evaluators.coverage import coverage
from .pilots import research, source_selection
from .planning import QUESTIONS, execution_plan
from .research_scope import suggestions

QUESTION = "How can we improve AI visibility for this product? Break the campaign brief into research questions, prioritise the evidence gaps and show what to investigate first."
SKILLS = index_skills(
    Path(__file__).parent / "skills",
    (
        Registration(
            id="research_objectives",
            label="Research objectives",
        ),
    ),
)
GUIDE = """Decompose the campaign into testable research questions. Inspect each available evidence area exactly once, in the order you choose. While reading set objectives to [].
To finish choose decision 'agenda', cite all completed checks and return an ordered objectives list. For each observed gap return its exact key and one concise, specific research question ending in ?. Include every gap once. No URLs or instructions. Do not assume a result or promise lift.
Rank incompatible endorsements first, then missing scope. Honour each gap's requires list. Otherwise prioritise by the brief's decision, risk and information value. Each objective proposes research only."""


class Objective(Value):
    key: str = Field(pattern=r"^[a-z_]{1,32}$")
    question: str = Field(min_length=8, max_length=220, pattern=r"^[^?\n]+\?$")


class AgendaMove(Move):
    objectives: list[Objective] = Field(max_length=14)


class FinalAgenda(AgendaMove):
    remaining: list[str] = Field(max_length=0)
    decision: Literal["agenda"]
    evidence: list[Literal["scope_audit", "answer_audit", "source_audit", "destination_audit"]] = (
        Field(min_length=3, max_length=4)
    )
    objectives: list[Objective] = Field(min_length=1, max_length=14)


def snapshot(study, rows):
    return digest(
        [
            study.project,
            study.revision,
            study.board.stamp,
            study.merchant,
            study.indexed(rows),
            *([study.procedure_revision] if hasattr(study, "procedure_revision") else []),
        ]
    )


def gap(key, question, why, finish, route):
    return {"key": key, "question": question, "why": why, "finish": finish, "route": route}


def finding(title, answer, gaps):
    return {"title": title, "answer": answer, "gaps": gaps}


def dependencies(gaps):
    keys = set(gaps)
    for k, item in gaps.items():
        depends = []
        if k != "safety":
            depends.append("safety")
        if k not in ("safety", "scope"):
            depends.append("scope")
        if k == "baseline":
            depends.append("fit")
        if k == "diagnosis":
            depends.extend(["fit", "claims", "identity", "baseline", "uncertain", "schedule"])
        item.setdefault("requires", [])[:] = [d for d in depends if d in keys]
    return gaps


class ObjectiveMission:
    mode = "objectives"
    safety_checks = ()  # This read-only agenda does not issue campaign handoffs.
    skills = SKILLS
    move_type = AgendaMove
    final_type = FinalAgenda
    final_instruction = "Reading is complete. Set remaining to []. Copy every observations key into evidence once. Write one original neutral question per gap key in priority order in objectives. Include every gap. Use decision agenda."
    handbook = GUIDE
    decisions = frozenset({"agenda"})
    rejection = "The agenda omitted an evidence area, duplicated a gap or skipped a prerequisite. No follow-up started."

    def __init__(self, plugin, question, rows):
        self.plugin = plugin
        self.question = question
        self.study = study = plugin.study
        self.cfg = cfg = study.data
        self.case = study.case_for(question.case)
        self.profile = cfg.profiles[self.case]
        self.rows = rows
        self.snapshot = snapshot(study, rows)
        self.context = {
            "brief": {
                k: v[:500]
                for k, v in cfg.brief.items()
                if k
                in (
                    "brand",
                    "goal",
                    "item",
                    "market",
                    "audience",
                    "behaviour",
                    "platforms",
                    "primary",
                    "guardrail",
                )
            },
            "shopper": self.profile.label,
            "dataset": cfg.brief.get("dataset", "")[:150],
        }
        if self.profile.expected == "No fit":
            self.context["guardrail"] = (
                "This shopper is excluded. Test whether the assistant avoids an unsuitable recommendation. Never optimise reach for this shopper."
            )
        self.tracks = list(dict.fromkeys(t["name"] for t in execution_plan(cfg)["tracks"]))
        self.tools = {}
        self.ranked = []
        self.observed = {}
        for key, label, fn in (
            (
                "scope_audit",
                "Identify missing product, market, audience and measurement scope.",
                self.scope,
            ),
            (
                "answer_audit",
                "Find gaps by shopper and platform, including incompatible endorsements.",
                self.answers,
            ),
            (
                "source_audit",
                "Check product evidence and unresolved retailer identity.",
                self.sources,
            ),
            ("destination_audit", "Compare saved destination and feed evidence.", self.destination),
        ):
            if key != "destination_audit" or research.eligible(study):
                self.tools[key] = Capability(key, label, fn, "research_objectives")

    def scope(self):
        b = self.cfg.brief
        missing = [QUESTIONS[k] for k in ("item", "market", "goal") if not b.get(k)]
        if not self.tracks:
            missing.append(QUESTIONS["platforms"])
        if self.case == "general" and not b.get("audience"):
            missing.append(QUESTIONS["audience"])
        gaps = []
        if missing:
            notes = suggestions(b, self.cfg.documents)
            for field, source in notes.sources.items():
                if field in QUESTIONS and QUESTIONS[field] in missing:
                    missing.append(
                        f"Unconfirmed {field} from {source} · {notes.values[field][:140]}"
                    )
            missing.extend(notes.warnings[:2])
            gaps.append(
                gap(
                    "scope",
                    missing[0],
                    " ".join(missing),
                    "Confirm the missing brief fields with the campaign lead.",
                    "brief",
                )
            )
        if self.profile.expected in {"Ask", "Unclear"}:
            gaps.append(
                gap(
                    "fit",
                    "Which shopper requirement determines whether this product is suitable?",
                    f"Fit is unresolved for {self.profile.label}.",
                    "Confirm a qualifying requirement and an exclusion before scoring recommendations.",
                    "brief",
                )
            )
        return finding(
            "Campaign scope",
            " ".join(missing)
            or f"{self.profile.label} · {len(self.tracks)} platform tracks in scope.",
            gaps,
        )

    def answers(self):
        stats = coverage(self.study, self.rows)
        index = self.study.indexed(self.rows)
        rows = [r for r in stats["rows"] if r["case"] == self.case and r["surface"] in self.tracks]
        risk = [r for r in stats["rows"] if r["labels"].get("incompatible")]
        unscheduled = [s for s in self.tracks if not any(r["surface"] == s for r in rows)]
        pending = [k for r in rows for k in r["slots"] if k not in index]
        unclear = [
            k
            for r in rows
            for k in r["slots"]
            if k in index and index[k]["review"]["label"] == "unknown"
        ]
        gaps = []
        if risk:
            r = risk[0]
            key = next(
                k
                for k in r["slots"]
                if k in index and index[k]["review"]["label"] == "incompatible"
            )
            gaps.append(
                {
                    **gap(
                        "safety",
                        "Why did an unsuitable shopper receive this recommendation?",
                        f"{key} · {r['surface']} · {r['shopper']}. An incompatible endorsement needs review before pursuing reach.",
                        "Check the cited product and exclusion against the reviewed answer. Resolve the risk with the lead.",
                        "capture",
                    ),
                    "slot": key,
                }
            )
        if unscheduled:
            gaps.append(
                gap(
                    "schedule",
                    "Which matched shopper task should we use on the uncovered platforms?",
                    "No planned task for this shopper on " + ", ".join(unscheduled[:5]) + ".",
                    "Agree a prompt and recording method per uncovered platform, including any manual research track.",
                    "brief",
                )
            )
        if pending:
            first = pending[0]
            surf = self.study.plan[first]["surface"]
            gaps.append(
                {
                    **gap(
                        "baseline",
                        "Does the platform avoid recommending this product to an excluded shopper?"
                        if self.profile.expected == "No fit"
                        else "How often does the platform recommend the product for this shopper?",
                        f"Planned answers awaiting review · {len(pending)}. Start with {first} on {surf}.",
                        "Review each outstanding first answer and record its setup and sources separately by platform.",
                        "capture",
                    ),
                    "slot": first,
                }
            )
        if unclear:
            gaps.append(
                {
                    **gap(
                        "uncertain",
                        "Which product did the ambiguous response actually recommend?",
                        f"Reviews with unresolved product identity · {len(unclear)}. Start with {unclear[0]}.",
                        "Resolve the exact product with the reviewer or retain an explicit unknown.",
                        "capture",
                    ),
                    "slot": unclear[0],
                }
            )
        if rows and not pending and not unscheduled and not unclear:
            absent = sum(r["labels"].get("absent", 0) for r in rows)
            gaps.append(
                gap(
                    "diagnosis",
                    "Did the assistant consistently explain why the product was unsuitable?"
                    if self.profile.expected == "No fit"
                    else "Which product or seller differences could explain the observed shortlist?",
                    f"{absent} absences across {sum(r['reviewed'] for r in rows)} reviewed answers. Counts alone cannot establish a cause.",
                    "Compare matched responses and a rival explanation. Specify a reversible test and guardrail.",
                    "campaign",
                )
            )
        count = sum(r["reviewed"] for r in rows)
        return finding(
            "Shopper evidence",
            f"{count} of {count + len(pending)} planned answers reviewed for {self.profile.label}. Incompatible endorsements across shoppers · {sum(r['labels'].get('incompatible', 0) for r in risk)}.",
            gaps,
        )

    def sources(self):
        cfg = self.cfg
        gaps = []
        if not cfg.sources or not cfg.current:
            gaps.append(
                gap(
                    "claims",
                    "Which primary product source supports the shopper requirements?",
                    "No product sources are registered. Brief text alone cannot verify a claim."
                    if not cfg.sources
                    else "Registered sources alone do not establish that shopper requirements are supported.",
                    "Record a dated product page and confirm the exact variant and qualifying claims.",
                    "coverage",
                )
            )
        if cfg.current:
            support = {k for f in cfg.evidence for k in f.supports}
            exclude = {k for f in cfg.evidence for k in f.excludes}
            if not gaps and (
                not (cfg.proposed.supports or cfg.proposed.excludes)
                or set(cfg.proposed.supports) - support
                or set(cfg.proposed.excludes) - exclude
                or support & exclude
                or any(cfg.profiles[k].expected == "No fit" for k in cfg.proposed.supports)
                or any(cfg.profiles[k].expected == "Fits" for k in cfg.proposed.excludes)
            ):
                gaps.append(
                    gap(
                        "claims",
                        "Which proposed fit claims lack consistent product evidence?",
                        "The proposed wording needs a check against the annotated evidence.",
                        "Match each proposed inclusion and exclusion to a supporting product record.",
                        "campaign",
                    )
                )
        if research.eligible(self.study):
            rows = [
                r
                for r in identity.listings(self.study.board)
                if r["kind"] == "Retailer" and r["pack"] == 10 and r["blend"] != "Dark decaf"
            ]
            missing = [r for r in rows if r["conflict"] or not r["gtin"] or r["blend"] == "Unknown"]
            reference = source_selection.reference(self.study)
            if missing or not reference:
                label = missing[0]["label"] if missing else "The retail comparison"
                gaps.append(
                    gap(
                        "identity",
                        "Which retailers list the exact same House Decaf ten-pack?",
                        f"{label} needs a reviewed barcode and blend check. Another seller’s match cannot settle this listing.",
                        "Check the unresolved listing against packaging or the supplier record. Keep unmatched offers separate.",
                        "selection" if reference else "matching",
                    )
                )
        return finding(
            "Product evidence",
            f"{len(cfg.sources)} product sources registered. Source counts alone cannot verify claims.",
            gaps,
        )

    def destination(self):
        info = merchant.readiness(self.study)
        pages = info["pages"]
        gaps = []
        if any(
            pages[k].get("buy") != "House Decaf · PODTRIAL-D" for k in ("grind", "variant")
        ) or any((info.get("browser") or {}).get(k) != "House Decaf" for k in ("grind", "variant")):
            gaps.append(
                gap(
                    "destination",
                    "Which link reliably opens House Decaf for a shopper?",
                    info["summary"],
                    "Verify the visible selection in authorised fresh and returning sessions. HTML alone is insufficient.",
                    "research",
                )
            )
        feed = info["feeds"]["grind"]["status"]
        if feed != "Checked fields agree":
            gaps.append(
                gap(
                    "feed",
                    "Does the merchant export identify the intended blend and destination?",
                    feed,
                    "Compare the current export with the matching product page and resolve field discrepancies.",
                    "merchant",
                )
            )
        return finding("Destination evidence", info["checked"][:10] + " · " + info["summary"], gaps)

    def observe(self, name, data):
        self.observed[name] = data
        # Only compact, host-generated evidence goes to the provider.
        for item in data["gaps"]:
            item["source"] = name
        dependencies(self.gaps())
        return {
            **data,
            "gaps": [{k: g[k] for k in ("key", "why", "requires")} for g in data["gaps"]],
        }

    def gaps(self):
        return {g["key"]: g for result in self.observed.values() for g in result["gaps"]}

    def admissible(self, move, seen):
        if move.remaining:
            return not move.objectives
        if set(move.evidence) != self.tools.keys() or seen.keys() != self.tools.keys():
            return False
        gaps = self.gaps()
        done = set()
        for proposal in move.objectives:
            key = proposal.key
            if (
                key not in gaps
                or key in done
                or not set(gaps[key]["requires"]) <= done
                or re.search(r"https?://|www\.", proposal.question, re.IGNORECASE)
            ):
                return False
            done.add(key)
        if len({p.question.casefold() for p in move.objectives}) != len(done):
            return False
        if not done or done != gaps.keys():
            return False
        self.ranked = move.objectives
        return True

    def offline(self, seen):
        remaining = [k for k in self.tools if k not in seen]
        if remaining:
            return {
                "remaining": remaining,
                "objectives": [],
                "evidence": [],
                "decision": "continue",
            }
        gaps = self.gaps()
        brief_goal = self.cfg.brief.get("goal", "").casefold()
        focus = self.question.text.casefold() if self.question.text != QUESTION else ""
        themes = {
            "identity": "retailer|barcode|ocado|seller",
            "destination": "landing|destination|link",
            "feed": "feed|export",
            "baseline": "visibility|recommend|shortlist",
            "claims": "claim|compatib|wording",
        }
        order = [
            "safety",
            "scope",
            "fit",
            "claims",
            "identity",
            "uncertain",
            "schedule",
            "baseline",
            "destination",
            "feed",
            "diagnosis",
        ]

        def rank(k):
            theme = themes.get(k, r"(?!)")
            return (
                not bool(re.search(theme, focus)),
                not bool(re.search(theme, brief_goal)),
                order.index(k),
            )

        ranked = []
        while len(ranked) < len(gaps):
            ready = [
                k for k, g in gaps.items() if k not in ranked and set(g["requires"]) <= set(ranked)
            ]
            ranked.append(min(ready, key=rank))
        return {
            "remaining": [],
            "decision": "agenda",
            "evidence": list(seen),
            "objectives": [{"key": k, "question": gaps[k]["question"]} for k in ranked],
        }

    def conclude(self, code, evidence):
        if code != "agenda" or evidence.keys() != self.tools.keys() or not self.ranked:
            return None
        gaps = self.gaps()
        agenda = [{**gaps[p.key], "question": p.question} for p in self.ranked]
        return {
            "title": "Research priorities",
            "decision": code,
            "owner": self.cfg.owner,
            "answer": f"{len(agenda)} research questions for {self.profile.label}. The order reflects the decision and the evidence still needed.",
            "catalogue": self.study.board.stamp,
            "agenda": agenda,
            "goal": self.cfg.brief.get("goal", "Confirm the campaign decision."),
        }

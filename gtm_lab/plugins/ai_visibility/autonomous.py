"""Portable campaign guidance and evidence gates for the autonomous mode."""

import re

from .decisions import digest
from .planning import QUESTIONS

PORTABLE = {
    "read_brief",
    "plan_campaign",
    "inspect_coverage",
    "check_sources",
    "test_copy",
    "next_capture",
    "compare_offers",
}
MERCHANT = {
    "verify_coverage",
    "inspect_responses",
    "propose_hypotheses",
    "inspect_merchant_readiness",
    "review_campaign_decision",
}
HANDBOOK = """The brief and shopper have already been supplied. Prioritise incompatible recommendations
and conflicting product claims. Separate synthetic observations, missing answers and reviewed labels.
Read shopper coverage when a baseline is planned, and test copy when a wording comparison exists,
before a handoff. An observed safety conflict is sufficient to hold immediately. Cite every relevant
check by its exact tool ID. Use one of these decisions:
clarify — read_brief or plan_campaign reveals missing product, market, objective or shopper requirement.
hold — inspect_coverage reveals an incompatible endorsement or test_copy shows a conflict, wrong fit or no improvement.
research — check_sources shows missing support, or test_copy shows unresolved evidence.
plan — inspect_coverage shows no baseline scheduled for the shopper.
collect — inspect_coverage shows a pending answer for this shopper. Cite next_capture as well for the exact task.
retest — only after a complete shopper baseline, supporting claims and a useful, safe wording change.
Cite inspect_coverage, check_sources and test_copy together.
investigate — complete shopper coverage supports investigating another cause.
For a listing change, check the proposed copy against the supplied evidence before recommending a test.
Never infer a platform effect from an annotated fit comparison."""
STAGING = """For an available storefront investigation you may instead choose review — cite inspect_coverage,
propose_hypotheses and review_campaign_decision. Require a shared supported task for an existing draft.
Use operator for an existing non-draft decision, citing inspect_coverage and review_campaign_decision.
Keep landing tests separate from retailer copy, even when they concern the same product."""


class CampaignMission:
    decisions = frozenset(
        {
            "clarify",
            "research",
            "collect",
            "hold",
            "operator",
            "review",
            "plan",
            "retest",
            "investigate",
        }
    )

    def __init__(self, plugin, question, rows):
        self.plugin = plugin
        self.question = question
        study = plugin.study
        self.case = study.case_for(question.case)
        self.cfg = cfg = study.data
        self.context = {
            "brief": cfg.brief,
            "shopper": cfg.profiles[self.case].label,
            "dataset": cfg.brief.get("dataset"),
            "has_wording_trial": bool(cfg.current),
        }
        self.snapshot = digest(
            [
                study.project,
                study.revision,
                study.board.stamp,
                study.decisions,
                study.merchant,
                rows,
                self.case,
            ]
        )
        available = PORTABLE.copy()
        if not cfg.current:
            available.remove("test_copy")
        if not cfg.offers:
            available.remove("compare_offers")
        self.handbook = HANDBOOK
        if study.merchant:
            available.update(MERCHANT)
            self.handbook += "\n" + STAGING
        self.tools = {t.name: t for t in plugin.tools(question, rows) if t.name in available}
        self.safety_checks = tuple(
            name
            for name, applicable in (
                ("inspect_coverage", bool(study.plan)),
                ("test_copy", bool(cfg.current)),
            )
            if applicable
        )
        self.missing = next(
            (QUESTIONS[k] for k in ("goal", "item", "market") if not cfg.brief.get(k)), None
        )

    def observe(self, name, raw):
        # Only compact typed evidence goes to the next step. Exclude raw chats,
        # reference documents, reviewer notes and the profile's expected label.
        data = {"title": raw["title"], "answer": raw["answer"][:1200]}
        if name == "inspect_coverage":
            rows = [r for r in raw["rows"] if r["case"] == self.case]
            data.update(
                reviewed=sum(r["reviewed"] for r in rows),
                planned=sum(r["planned"] for r in rows),
                rows=[
                    {k: r[k] for k in ("surface", "reviewed", "planned", "labels")} for r in rows
                ],
                incompatible=sum(r["labels"].get("incompatible", 0) for r in raw["rows"]),
            )
            data["answer"] = (
                f"{data['reviewed']} of {data['planned']} planned answers reviewed for {self.context['shopper']}. {data['incompatible']} incompatible endorsements across shoppers."
            )
        elif name == "test_copy":
            data.update(rows=raw["rows"], copy=raw["copy"], risk=self.copy_risk(raw["rows"]))
        elif name == "check_sources":
            data.update(sources=raw["sources"][:4], documents=len(self.cfg.documents))
            if self.cfg.documents:
                data["answer"] = (
                    " ".join(s["claim"] for s in data["sources"][:2])
                    or "Review the supplied documents with the operator."
                )
        elif name == "plan_campaign":
            data["missing"] = raw["strategy"]["missing"]
        elif name == "next_capture" and raw.get("slot"):
            data.update(slot=raw["slot"], setup=raw["setup"])
        elif name == "propose_hypotheses":
            tests = raw["competition"]["tests"]
            if tests:
                data["leading"] = {
                    k: tests[0][k] for k in ("kind", "title", "tasks", "signal", "rival", "stop")
                }
                data["leading"]["records"] = tests[0].get("records", [])
        elif name == "review_campaign_decision":
            data.update({k: raw[k] for k in ("stage", "support", "next_action", "revision")})
        return data

    def copy_risk(self, rows):
        cfg = self.cfg
        for key, profile in cfg.profiles.items():
            claims = [cfg.proposed, *cfg.evidence]
            positive = any(key in f.supports for f in claims)
            negative = any(key in f.excludes for f in claims)
            if (
                (positive and negative)
                or (positive and profile.expected == "No fit")
                or (negative and profile.expected == "Fits")
            ):
                return f"The proposed claim conflicts with the evidence for {profile.label}."
        if any("Conflict" in (r["current"], r["proposed"]) for r in rows):
            return "The annotated evidence conflicts."
        expected = cfg.profiles[self.case].expected
        if expected in {"Fits", "No fit"} and any(
            r["current"] == expected and r["proposed"] != expected for r in rows
        ):
            return "The change loses an existing fit signal."
        return None

    def conclude(self, code, evidence):
        """Validate the proposed handoff against exactly the cited observations."""
        cfg = self.cfg
        stats = evidence.get("inspect_coverage")
        copy = evidence.get("test_copy")
        source = evidence.get("check_sources")
        task = evidence.get("next_capture", {})
        decision = evidence.get("review_campaign_decision", {})
        lead = evidence.get("propose_hypotheses", {}).get("leading", {})
        expected = cfg.profiles[self.case].expected

        def report(title, action, **fields):
            return {
                "title": title,
                "answer": action,
                "owner": cfg.owner,
                "decision": code,
                **fields,
            }

        staging = (
            {"stage": decision["stage"]}
            if decision and decision["stage"] not in {"Draft", "Unavailable"}
            else {}
        )
        if stats and stats["incompatible"]:
            return (
                report(
                    "Hold the change",
                    "Investigate the incompatible endorsement before pursuing exposure."
                    + (" Open the current decision to manage staging." if staging else ""),
                    **staging,
                )
                if code == "hold"
                else None
            )
        if copy and copy["risk"]:
            return (
                report(
                    "Withhold the wording",
                    copy["risk"]
                    + " Verify the exact product before testing."
                    + (" Open the current decision to manage staging." if staging else ""),
                    **staging,
                )
                if code == "hold"
                else None
            )
        if code == "clarify" and ("read_brief" in evidence or "plan_campaign" in evidence):
            gap = self.missing or (
                "Which shopper requirement determines fit?" if expected == "Ask" else None
            )
            if gap:
                return report("Clarify the brief", gap)
        if self.missing or expected == "Ask":
            return None
        if code == "operator" and staging and stats:
            return report("Staging · " + decision["stage"], decision["next_action"], **staging)
        if code == "research" and source and not source["sources"] and not source["documents"]:
            return report(
                "Verify the product",
                "Add a dated product source and confirm fit with the product owner.",
            )
        if copy:
            rows = copy["rows"]
            if expected == "Unclear" or not cfg.evidence or rows[-1]["proposed"] != expected:
                if code == "research":
                    return report(
                        "Confirm shopper fit",
                        "Verify and annotate the exact product requirements before testing.",
                    )
                if code == "retest":
                    return None
            if all(r["current"] == r["proposed"] for r in rows) and code in {"hold", "retest"}:
                return (
                    report(
                        "No fit improvement",
                        "Keep the current wording and investigate another explanation.",
                    )
                    if code == "hold"
                    else None
                )
        if not stats:
            return None
        if (
            code == "review"
            and decision.get("stage") == "Draft"
            and lead.get("kind") == "landing"
            and set(lead["tasks"]).intersection(decision["support"])
        ):
            return report(
                "Review the storefront hypothesis",
                ("Hold the listing change. " if cfg.current else "")
                + "Confirm scope and review the draft with the operator. The shared destination does not establish a retailer wording effect. No staging or publication is authorised.",
                stage="Draft",
            )
        if not stats["planned"]:
            return (
                report(
                    "Design the baseline", "Schedule an unbranded shopper question and a control."
                )
                if code == "plan"
                else None
            )
        if stats["reviewed"] < stats["planned"]:
            if code == "collect" and task.get("slot"):
                return report(
                    "Complete the baseline",
                    "The missing answer remains unknown. Collect the next answer in a fresh session for human review.",
                    slot=task["slot"],
                    prompt=task["answer"],
                    setup=task["setup"],
                )
            return None
        if code == "retest" and copy and source and source["sources"]:
            return report(
                "Propose a matched wording test",
                "Repeat the same questions under comparable conditions. Track appropriate recommendations and exclusions separately. Stop on a new incompatible endorsement. Human approval required.",
            )
        if code == "investigate":
            return report(
                "Investigate the observed gap",
                "Compare the reviewed answers with verified product details before choosing an intervention.",
            )
        return None

    def offline(self, seen):
        """Transparent local policy. Rebuild the remaining sequence after each read."""

        def plan(*tools):
            return {
                "remaining": [t for t in tools if t in self.tools and t not in seen],
                "decision": "continue",
                "evidence": [],
            }

        def stop(code):
            return {"remaining": [], "decision": code, "evidence": list(seen)}

        missing_safety = [name for name in self.safety_checks if name not in seen]
        if missing_safety:
            return plan(*missing_safety)
        stats = seen.get("inspect_coverage")
        if (stats and stats["incompatible"]) or seen.get("test_copy", {}).get("risk"):
            return stop("hold")
        if self.missing or self.cfg.profiles[self.case].expected == "Ask":
            return stop("clarify") if "read_brief" in seen else plan("read_brief")
        storefront = "propose_hypotheses" in self.tools
        if storefront and not self.plugin.study.decisions:
            # A specific listing request keeps the budget for product claims.
            storefront = not re.search(
                r"\b(?:wording|copy|ocado|compatibility)\b", self.question.text, re.IGNORECASE
            )
        if not stats:
            if storefront:
                return plan("inspect_coverage", "propose_hypotheses", "review_campaign_decision")
            return plan("inspect_coverage", "test_copy", "check_sources")
        if stats["incompatible"]:
            return stop("hold")
        if storefront:
            if (
                self.cfg.current
                and not self.plugin.study.decisions
                and stats["reviewed"] < stats["planned"]
            ):
                return stop("collect") if "next_capture" in seen else plan("next_capture")
            if self.plugin.study.decisions and "review_campaign_decision" not in seen:
                return plan("review_campaign_decision")
            if self.plugin.study.decisions:
                stage = seen["review_campaign_decision"]["stage"]
                if stage not in {"Draft", "Unavailable"}:
                    return stop("operator")
                # A reopened draft still needs a pending baseline answer. Preserve
                # the fourth read for that task after the safety and decision checks.
                if self.cfg.current and stats["reviewed"] < stats["planned"]:
                    return stop("collect") if "next_capture" in seen else plan("next_capture")
            if "propose_hypotheses" not in seen:
                return plan("propose_hypotheses", "review_campaign_decision")
            if "review_campaign_decision" not in seen:
                return plan("review_campaign_decision")
            if seen["review_campaign_decision"]["stage"] not in {"Draft", "Unavailable"}:
                return stop("operator")
            if self.conclude("review", seen):
                if "test_copy" in self.tools and "test_copy" not in seen:
                    return plan("test_copy")
                return stop("review")
        if "test_copy" in self.tools and "test_copy" not in seen and not storefront:
            if stats["planned"] > stats["reviewed"]:
                return plan("test_copy", "check_sources", "next_capture")
            return plan("test_copy", "check_sources")
        if seen.get("test_copy", {}).get("risk"):
            return stop("hold")
        if not storefront and "check_sources" not in seen:
            return (
                plan("check_sources", "next_capture")
                if stats["planned"] > stats["reviewed"]
                else plan("check_sources")
            )
        if self.conclude("research", seen):
            return stop("research")
        if not stats["planned"]:
            return stop("plan")
        if stats["reviewed"] < stats["planned"]:
            return stop("collect") if "next_capture" in seen else plan("next_capture")
        for code in ("hold", "retest", "investigate"):
            if self.conclude(code, seen):
                return stop(code)
        return stop("investigate")

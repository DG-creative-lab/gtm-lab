"""A single turn, across a previously reviewed agenda, with one shared check budget."""

from functools import partial
from pathlib import Path
from typing import Literal

from pydantic import Field

from gtm_lab.harness.planner import READS, Move
from gtm_lab.harness.ports import Capability
from gtm_lab.harness.skills import Registration, index_skills

from . import identity, merchant, objectives
from .decisions import digest
from .pilots import research, source_selection

QUESTION = "Investigate the ready research questions together. Reassess after each finding and prepare one evidence report for the ecommerce lead."
SKILLS = index_skills(
    Path(__file__).parent / "skills",
    (
        Registration(
            id="research_programme",
            label="Multi-objective research",
        ),
    ),
)
GUIDE = """Coordinate checks across the supplied research priorities. You have at most four checks TOTAL, not four per question. Choose the order and revisit it after each observation. Work across distinct objectives. Use authorised public checks before saved fallbacks when possible.
For retail identity prioritise the unresolved listing. If verified, corroborate with one reviewed retailer. Never put two reviewed references in a plan. Never substitute two other stores for that listing. For the destination compare shared_page before decaf_page. Reserve two checks for that pair when possible. Check feed implications when HTML differs. A blocked site cannot be retried. The host retires unavailable checks and carries findings into the remaining work.
If an objective has no available tool, leave it for operator review. When no checks remain, issue decision 'report' with an empty remaining list. Cite EVERY observed tool ID once. The host writes the findings and next actions. Never infer checkout, platform ranking or permission to change evidence."""
LABELS = {
    "safety": "Shopper safety",
    "scope": "Brief",
    "fit": "Shopper fit",
    "claims": "Product claims",
    "identity": "Retail identity",
    "baseline": "Shopper baseline",
    "schedule": "Platform coverage",
    "uncertain": "Ambiguous response",
    "diagnosis": "Shortlist analysis",
    "destination": "Decaf destination",
    "feed": "Merchant feed",
}


class FinalReport(Move):
    remaining: list[str] = Field(max_length=0)
    decision: Literal["report"]
    evidence: list[str] = Field(min_length=1, max_length=READS)


def current_agenda(plugin, question, rows, parent):
    """Use only a scoped stored result. Rebuild dependencies and destinations from current facts."""
    mission = objectives.ObjectiveMission(plugin, question, rows)
    trace = parent.get("autonomy", {})
    if (
        parent.get("status") != "complete"
        or trace.get("mode") != "objectives"
        or trace.get("snapshot") != mission.snapshot
        or parent.get("case") != question.case
        or parent.get("report", {}).get("decision") != "agenda"
    ):
        raise ValueError("Refresh research priorities for this shopper.")
    for name, tool in mission.tools.items():
        mission.observe(name, tool.call())
    gaps = mission.gaps()
    ordered = {}
    for item in parent["report"]["agenda"]:
        key = item["key"]
        if key in ordered or key not in gaps or not set(gaps[key]["requires"]) <= ordered.keys():
            raise ValueError("Research priorities changed.")
        ordered[key] = {**gaps[key], "question": item["question"]}
    if not ordered or ordered.keys() != gaps.keys():
        raise ValueError("Incomplete research priorities.")
    return mission, ordered


def basis(mission, agenda):
    """Digest relevant saved evidence only. The source records stay in their own stores."""
    study = mission.study
    state = study.merchant or {}
    answers = study.indexed(mission.rows)
    selected = {k: v for k, v in answers.items() if study.plan[k]["case"] == mission.case}
    relevant = {
        "identity": study.board.stamp,
        "destination": [state.get(k) for k in ("checked", "pages", "browser")],
        "feed": [state.get("checked"), state.get("feeds", {}).get("grind")],
        "safety": {k: v for k, v in answers.items() if v["review"]["label"] == "incompatible"},
        "baseline": selected,
        "uncertain": {k: v for k, v in selected.items() if v["review"]["label"] == "unknown"},
        "diagnosis": [selected, study.board.stamp],
    }
    return {
        k: digest([v["why"], v.get("slot"), v["requires"], relevant.get(k)])
        for k, v in agenda.items()
    }


class Programme:
    mode = "programme"
    safety_checks = ()  # This read-only report does not issue campaign handoffs.
    skills = SKILLS
    decisions = frozenset({"report"})
    handbook = GUIDE
    final_type = FinalReport
    final_instruction = "No more reads. Set remaining to [], decision to report, and evidence to the exact list of observations keys."
    rejection = "The proposed check or citation set conflicts with the research plan. Review the saved observations."

    def __init__(self, plugin, question, rows, parent, pages, *, reader=None):
        if type(pages) is not int or not 0 <= pages <= READS:
            raise ValueError("Invalid shared page allowance")
        mission, agenda = current_agenda(plugin, question, rows, parent)
        self.configure(mission, agenda, parent["id"], pages, reader)

    def configure(self, mission, agenda, parent_id, pages, reader, skip=()):
        self.agenda = agenda
        self.plugin = plugin = mission.plugin
        self.question = question = mission.question
        self.audit = mission
        self.snapshot = mission.snapshot
        self.run_scope = {"parent": parent_id, "pages": pages}
        self.ready = [k for k, v in self.agenda.items() if not v["requires"] and k not in skip]
        self.context = {
            "shopper": mission.profile.label,
            "priorities": [self.agenda[k]["question"] for k in self.ready],
            "public_page_limit": pages,
        }
        self.tools = {}
        self.groups = {}
        self.public = set()
        self.records = {}
        self.web_count = 0
        self.retail = None
        self.target = None
        self.hold = False
        if pages:
            if "identity" in self.ready and self.agenda["identity"]["route"] == "selection":
                self.retail = source_selection.SourceSelection(plugin, question, reader=reader)
                unresolved = {
                    r["url"]
                    for r in identity.listings(plugin.study.board)
                    if r["kind"] == "Retailer"
                    and r["pack"] == 10
                    and r["blend"] != "Dark decaf"
                    and (r["conflict"] or not r["gtin"] or r["blend"] == "Unknown")
                }
                self.target = next(
                    (k for k, v in self.retail.routes.items() if v["url"] in unresolved), None
                )
                if self.target:
                    selected = self.retail.routes[self.target]["site"]
                    self.context["unresolved_retailer"] = selected
                    self.add(
                        "identity",
                        self.target,
                        "Unresolved retailer",
                        self.retail.tools[self.target].call,
                        True,
                    )
                    for k, v in self.retail.routes.items():
                        if v["reviewed"] and v["site"] != selected:
                            self.add(
                                "identity",
                                k,
                                "Reviewed reference · " + v["site"],
                                self.retail.tools[k].call,
                                True,
                            )
            if "destination" in self.ready and pages >= 2:
                destination = research.DestinationResearch(plugin, question, reader=reader)
                for name in ("shared_page", "decaf_page"):
                    tool = destination.tools[name]
                    self.add("destination", name, tool.description, tool.call, True)
            if not self.public:
                raise ValueError("No eligible public comparison within this budget.")
        for key in self.ready:
            if not any(self.groups[k] == key for k in self.public):
                self.add(
                    key,
                    "saved_" + key,
                    "Review saved " + LABELS[key] + " evidence",
                    partial(self.saved, key),
                )
        self.rebalance()

    def checkpoint(self, result):
        state = {
            "version": 1,
            "campaign": self.plugin.study.revision,
            **(
                {"procedures": self.plugin.study.procedure_revision}
                if hasattr(self.plugin.study, "procedure_revision")
                else {}
            ),
            "basis": basis(self.audit, self.agenda),
        }
        if result["status"] != "complete":
            # Retain observed work but never turn an invalid final answer into a recommendation.
            partial = []
            for key, item in self.agenda.items():
                row = self.detail(key)
                if self.evidence(key):
                    row.update(
                        status="Human review",
                        finding="Check recorded before interruption. Inspect the earlier trace before drawing a conclusion.",
                        action=item["finish"],
                    )
                partial.append(row)
            state["partial"] = partial
        return state

    def add(self, group, name, description, call, public=False):
        self.tools[name] = Capability(
            name, ("Public · " if public else "Local · ") + description, call, "research_programme"
        )
        self.groups[name] = group
        if public:
            self.public.add(name)

    def saved(self, key):
        """Local checks never load raw chat text, product page text or capture notes."""
        study = self.plugin.study
        item = self.agenda[key]
        answer = item["why"]
        if key == "identity":
            rows = [
                r
                for r in identity.listings(study.board)
                if r["kind"] == "Retailer" and r["pack"] == 10
            ]
            answer += f" {sum(bool(r['gtin']) and not r['conflict'] for r in rows)} of {len(rows)} reviewed retail records carry an uncontested barcode."
        elif key in ("destination", "feed"):
            info = merchant.readiness(study)
            answer = (
                info["checked"][:10]
                + " · "
                + (
                    info["inspection"]
                    if key == "destination"
                    else "Grind export · " + info["feeds"]["grind"]["status"]
                )
            )
            if key == "feed":
                feed = info["feeds"]["grind"]
                if feed.get("at"):
                    answer = feed["at"][:10] + " · Grind export · " + feed["status"]
                    if feed.get("issues"):
                        answer += " · " + ", ".join(feed["issues"])
        elif item.get("slot"):
            slot = item["slot"]
            task = study.plan[slot]
            row = study.indexed(self.audit.rows).get(slot)
            status = row["review"]["label"] if row else "no reviewed response"
            answer = f"{slot} · {task['surface']} · {status}. " + answer
        elif key == "claims":
            answer += f" Registered sources · {len(study.data.sources)}. Annotated claims · {len(study.data.evidence)}."
        elif key == "schedule":
            answer += (
                " Compare like-for-like tasks across " + ", ".join(self.audit.tracks[:5]) + "."
            )
        return {"title": LABELS[key], "answer": answer}

    def evidence(self, group):
        return {k: v for k, v in self.records.items() if self.groups[k] == group}

    def rebalance(self):
        """Retire work at the effect boundary, including partially affordable comparisons."""
        slots = READS - len(self.records)
        allowance = min(slots, self.run_scope["pages"] - self.web_count)
        retail = self.evidence("identity")
        landing = self.evidence("destination")
        active = set(self.ready)
        if self.target:
            if self.target in retail and retail[self.target]["state"] != "verified":
                active.discard("identity")
            if len(retail) >= 2:
                active.discard("identity")
        if "shared_page" in landing and research.outcome(landing):
            active.discard("destination")
        for name in list(self.tools):
            key = self.groups[name]
            drop = not slots or name in self.records or key not in active
            if name in self.public:
                drop |= self.hold or allowance < 1
                if key == "destination" and "shared_page" not in landing:
                    drop |= allowance < 2
                if key == "identity" and name != self.target:
                    drop |= any(k != self.target for k in retail) or (
                        self.target not in retail and allowance < 2
                    )
            if drop:
                del self.tools[name]
        # A link mismatch changes the feed question even if the export was reviewed earlier.
        signal = landing.get("shared_page", {}).get("target")
        if signal == "regular" and "saved_feed" in self.tools:
            self.tools["saved_feed"] = Capability(
                "saved_feed",
                "Local · Check feed after wrong default blend",
                partial(self.saved, "feed"),
                "research_programme",
            )
        self.context["public_pages_left"] = allowance
        self.context["next_priorities"] = list(dict.fromkeys(self.groups[k] for k in self.queue()))

    def queue(self):
        def rank(k):
            key = self.groups[k]
            # Protect the two-page comparison when the remaining allowance is tight.
            landing = self.evidence("destination")
            if k == "decaf_page" and "shared_page" in landing:
                return (0, 0)
            if (
                k == "shared_page"
                and min(READS - len(self.records), self.run_scope["pages"] - self.web_count) == 2
            ):
                return (1, 0)
            if k in self.public:
                return (2, self.ready.index(key))
            if key == "feed" and landing.get("shared_page", {}).get("target") == "regular":
                return (3, 0)
            return (4, self.ready.index(key))

        return sorted(self.tools, key=rank)

    def offline(self, seen):
        if not self.tools:
            return {"remaining": [], "decision": "report", "evidence": list(seen)}
        plan = []
        reference = False
        queue = self.queue()
        # Show both halves of the comparison in the draft even before the first read.
        if "shared_page" in queue:
            queue.remove("decaf_page")
            queue.insert(queue.index("shared_page") + 1, "decaf_page")
            if (
                self.target not in seen
                and min(READS - len(seen), self.run_scope["pages"] - self.web_count) == 3
            ):
                queue = [k for k in queue if self.groups[k] != "identity" or k == self.target]
        for k in queue:
            if k in self.public and self.groups[k] == "identity" and k != self.target:
                if reference:
                    continue
                reference = True
            if (
                k in self.public
                and sum(t in self.public for t in plan) >= self.run_scope["pages"] - self.web_count
            ):
                continue
            plan.append(k)
            if len(plan) == READS - len(seen):
                break
        return {"remaining": plan, "decision": "continue", "evidence": []}

    def admissible(self, move, seen):
        if not move.remaining:
            return not self.tools and set(move.evidence) == seen.keys()
        web = [k for k in move.remaining if k in self.public]
        if len(web) + self.web_count > self.run_scope["pages"]:
            return False
        retailers = [k for k in web if self.groups[k] == "identity"]
        if retailers and self.target not in seen and retailers[0] != self.target:
            return False
        if sum(k != self.target for k in retailers) > 1:
            return False
        if "decaf_page" not in web or "shared_page" in seen:
            return True
        return "shared_page" in web and web.index("shared_page") < web.index("decaf_page")

    def observe(self, name, data):
        key = self.groups[name]
        public = name in self.public
        self.web_count += int(public)
        if public and key == "identity":
            data = self.retail.observe(name, data)
            self.hold = data["state"] == "conflict"
        data.update(area=key, public=public)
        self.records[name] = data
        if public and key == "destination" and research.outcome(self.evidence(key)) == "unstable":
            self.hold = True
        self.rebalance()
        data["remaining_pages"] = self.run_scope["pages"] - self.web_count
        data["next_areas"] = self.context["next_priorities"]
        return data

    def detail(self, key):
        item = self.agenda[key]
        findings = self.evidence(key)
        status = "Review"
        summary = item["why"]
        action = item["finish"]
        if item["requires"]:
            status = "Waiting"
        elif not findings:
            status = "Deferred"
        elif key == "identity" and self.target:
            target = findings.get(self.target)
            code, sites = source_selection.status(findings.values())
            if code == "reconcile":
                status = "Hold"
                summary = "Conflicting barcode or product details. Keep the listings separate."
            elif target and target["state"] == "different":
                summary = (
                    target["site"]
                    + " lists a different barcode. Keep the offers separate pending verification."
                )
                status = "Hold"
            elif code == "corroborated" and target and target["state"] == "verified":
                summary = (
                    "Barcode corroborated on "
                    + " and ".join(sites)
                    + ". Review the match before grouping offers."
                )
            else:
                status = "Open"
                label = self.retail.routes[self.target]["site"]
                summary = (
                    f"{label} matches the reference barcode. A second current record is missing."
                    if target and target["state"] == "verified"
                    else f"{label} remains unconfirmed. Other stores cannot establish its identity."
                )
        elif key == "destination" and "shared_page" in findings:
            code = research.outcome(findings)
            if code:
                summary = research.OUTCOMES[code][1]
                if code in ("unstable", "mismatch", "unknown"):
                    action = (
                        research.OUTCOMES[code][0]
                        + ". Resolve the discrepancy before a browser test."
                    )
                status = {"unknown": "Open", "mismatch": "Hold", "unstable": "Hold"}.get(
                    code, "Review"
                )
            else:
                status = "Open"
                summary = "Only the shared page was checked. The variant comparison remains open."
        else:
            status = "Human review" if key in ("scope", "fit", "safety", "uncertain") else "Open"
            summary = next(iter(findings.values()))["answer"]
        if (
            key == "feed"
            and self.records.get("shared_page", {}).get("target") == "regular"
            and not item["requires"]
        ):
            action = "Check the feed URL against the Decaf selector. The shared HTML buy link targeted regular House."
        return {
            "key": key,
            "label": LABELS[key],
            "question": item["question"],
            "status": status,
            "finding": summary,
            "action": action,
            "checks": list(findings),
            "requires": item["requires"],
        }

    def conclude(self, code, evidence):
        if code != "report" or self.tools or evidence.keys() != self.records.keys():
            return None
        items = [self.detail(k) for k in self.agenda]
        first = next((i for i in items if i["status"] == "Hold"), items[0])
        if self.records.get("shared_page", {}).get("target") == "regular" and "feed" in self.agenda:
            feed = next(i for i in items if i["key"] == "feed")
            feed["checks"].append("shared_page")
        checked = len({self.groups[k] for k in evidence})
        return {
            "title": "Research report",
            "decision": "report",
            "owner": self.audit.cfg.owner,
            "answer": f"Investigated {checked} of {len(items)} priorities. {first['action']} No catalogue or campaign changes were made.",
            "programme": {
                "items": items,
                "checked": checked,
                "pages": self.web_count,
                "limit": self.run_scope["pages"],
                "parent": self.run_scope["parent"],
                "hold": self.hold,
            },
            "catalogue": self.plugin.study.board.stamp,
        }

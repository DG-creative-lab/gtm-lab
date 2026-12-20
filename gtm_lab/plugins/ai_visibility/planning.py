"""Local scoping and a reproducible research proposal. No platform calls or publishing."""

import json
import re
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, StrictBool, model_validator

from gtm_lab.campaigns.brief import Campaign, Profile, Slot
from gtm_lab.contracts import Name, Text, Value
from gtm_lab.knowledge_base.library import Selection, Snapshot, normal
from gtm_lab.knowledge_base.references import Document

from . import research_scope

# A study can include tracks which cannot enter the human-reviewed consumer ledger.
PLATFORMS = {
    "ChatGPT Search": (
        "Hold market and wording fixed. Vary one requirement in fresh searches. Log product cards, independent citations, seller links and ads separately.",
        "Does adding a purchase constraint change the organic shortlist?",
    ),
    "ChatGPT Dots": (
        "Separate disclosed case. Get permission first. Record prior context and any visible browsing. Never assume empty memory.",
        "When a current need conflicts with past preferences, which one does the answer follow?",
    ),
    "Meta Muse": (
        "Record account continuity, visible connectors, product choice and destination. Keep the sequence together.",
        "Does naming a delivery need change the seller for the same product?",
    ),
    "Google AI Overviews": (
        "Separate search sample. Record panel presence, cited pages and explicit endorsements. Keep missing panels separate from errors.",
        "Does adding a product attribute change panel presence or which pages are cited?",
    ),
    "Google AI Mode": (
        "Capture complete first answers in AI Mode. Keep provider exports separate from browser reviews.",
        "Do adjacent search intents change which sellers and product facts appear?",
    ),
}
QUEUE = {"ChatGPT Search", "Meta Muse", "Google AI Mode"}
QUESTIONS = {
    "brand": "Which brand are we studying?",
    "item": "Which product or range?",
    "market": "Which market?",
    "goal": "What decision should this study inform?",
    "audience": "Who would benefit from this product?",
    "behaviour": "How do they shop or decide?",
    "demographics": "Any relevant demographic constraints?",
    "platforms": "Where should we measure visibility?",
}


class Intake(Value):
    selection: Selection | None = None
    text: str = Field(min_length=1, max_length=12000)
    documents: list[Document] = Field(default_factory=list, max_length=7)

    @model_validator(mode="after")
    def clean(self):
        if len(self.text) + sum(len(d.text) for d in self.documents) > 12000:
            raise ValueError("Limit the brief and client notes to 12,000 characters combined.")
        if any(
            "\0" in text or re.search(r"sk-[a-zA-Z0-9_-]{16,}|Bearer\s+\S+", text, re.IGNORECASE)
            for text in [self.text, *(v for d in self.documents for v in (d.title, d.text))]
        ):
            raise ValueError("Remove credentials or binary data from the brief.")
        return self


class Clarification(Intake):
    scope: dict[str, Annotated[str, Field(max_length=2000)]] | None = Field(
        default=None, max_length=len(research_scope.FIELDS)
    )


def clarify(intake: Intake, selected: Snapshot | None = None, *, scope=None):
    """Prefill explicit labels, or check document provenance against an edited scope."""
    if scope is not None:
        notes = research_scope.suggestions(scope, intake.documents)
        matches = dict(notes.matches)
        if selected:
            if selected.conflicts(scope):
                raise ValueError(
                    "The edited scope differs from the selected catalogue product. Update the selection or use the brief alone."
                )
            for key in selected.fields():
                if scope.get(key):
                    matches[key] = selected.summary()
        return {"document_sources": matches, "warnings": notes.warnings}
    text = intake.text
    fields = {}
    for key, value in research_scope.labels(text):
        if key in {*QUESTIONS, "question", "website"}:
            fields[key] = value
    if not fields:
        fields["goal"] = text if len(text) <= 2000 else ""
        match = re.search(r"\bvisibility (?:for|of) ([\w&'’.-]+)", text, re.IGNORECASE)
        if match and not (selected and normal(match[1]) == normal(selected.brand.split()[0])):
            fields["brand"] = match[1].strip(".")
        if re.search(r"\b(?:UK|United Kingdom)\b", text, re.IGNORECASE):
            fields["market"] = "UK"
    borrowed = {}
    if selected:
        if selected.conflicts(fields):
            raise ValueError(
                "The brief and library selection disagree. Change the selected product or clear it to use only the brief."
            )
        for key, value in selected.fields().items():
            if not fields.get(key):
                fields[key] = value
                borrowed[key] = selected.summary()
    notes = research_scope.suggestions(fields, intake.documents)
    fields.update(notes.values)
    requested = fields.pop("platforms", "")
    shorthand = {
        "gpt": "ChatGPT Search",
        "chatgpt": "ChatGPT Search",
        "dots": "ChatGPT Dots",
        "muse": "Meta Muse",
        "ai overviews": "Google AI Overviews",
        "ai mode": "Google AI Mode",
    }
    names = set()
    for name in re.split(r"[,;/]", requested):
        key = name.strip().casefold()
        names.add(shorthand.get(key, key).casefold())
    fields["platforms"] = [k for k in PLATFORMS if k.casefold() in names]
    return {
        "values": fields,
        "document_sources": {**borrowed, **notes.sources},
        "warnings": notes.warnings,
        "questions": QUESTIONS,
        "missing": [k for k in QUESTIONS if not fields.get(k) and k != "demographics"],
        "platforms": [
            {"name": name, "method": method, "queue": name in QUEUE}
            for name, (method, _) in PLATFORMS.items()
        ],
    }


class Scope(Value):
    brand: Name
    item: Name
    market: Name
    goal: Text
    audience: Name
    behaviour: Text
    demographics: str = Field(default="", max_length=140)
    platforms: list[Name] = Field(min_length=1, max_length=len(PLATFORMS))
    website: str = Field(default="", max_length=500)
    question: str = Field(default="", max_length=800)
    fit: Literal["Unclear", "Fits", "Ask", "No fit"] = "Unclear"

    @model_validator(mode="after")
    def validate_scope(self):
        chosen = set(self.platforms)
        if len(chosen) != len(self.platforms) or chosen - PLATFORMS.keys():
            raise ValueError("Choose distinct supported platforms.")
        if self.question and re.search(
            r"(?<!\w)" + re.escape(self.brand) + r"(?!\w)", self.question, re.IGNORECASE
        ):
            raise ValueError("Remove the target brand from the discovery question.")
        return self


class Proposal(Value):
    name: str = Field(min_length=1, max_length=80)
    intake: Intake
    scope: Scope

    def campaign(self, selected: Snapshot | None = None):
        s = self.scope
        brief = {
            **s.model_dump(exclude={"platforms", "fit", "question"}, exclude_defaults=True),
            "platforms": ", ".join(s.platforms),
            "demographics": s.demographics or "No restriction specified",
        }
        if s.question:
            brief["question"] = s.question
        slots = {
            f"pilot-{index}": Slot(case="target", surface=platform, prompt=s.question, repeat=1)
            for index, platform in enumerate(s.platforms, 1)
            if s.question and platform in QUEUE
        }
        if selected:
            clarify(self.intake, selected)
            if selected.conflicts(brief):
                raise ValueError(
                    "Choose the matching brand, product and market or go back and clear the library selection."
                )
        return Campaign(
            library=selected,
            brief=brief,
            documents=[
                Document(title=research_scope.ORIGINAL, text=self.intake.text),
                *self.intake.documents,
            ],
            profiles={"target": Profile(label=s.audience, expected=s.fit)},
            default_case="target",
            plan=slots,
        )

    def preview(self, selected: Snapshot | None = None):
        campaign = self.campaign(selected)
        plan = execution_plan(campaign)
        revision = sha256(
            json.dumps([self.name, campaign.revision, plan], sort_keys=True).encode()
        ).hexdigest()
        return {"revision": revision, "plan": plan}


class Approval(Proposal):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved: StrictBool

    @model_validator(mode="after")
    def confirm(self):
        if not self.approved:
            raise ValueError("Confirm the plan before creating the project.")
        return self


def execution_plan(campaign: Campaign):
    b = campaign.brief
    platforms = [x.strip() for x in b.get("platforms", "").split(",") if x.strip()]
    if not platforms:
        platforms = list(dict.fromkeys(s.surface for s in campaign.plan.values()))
    missing = [
        q for k, q in QUESTIONS.items() if k not in ("demographics", "platforms") and not b.get(k)
    ]
    if not platforms:
        missing.append(QUESTIONS["platforms"])
    inventory = [
        (
            "Brand website",
            (
                b.get("website", "")
                + " Confirm the official product page, variant and supported claims."
            ).strip(),
        ),
        (
            "Retailers and marketplaces",
            "Find stockists. Match pack, seller, price, availability and feed details.",
        ),
        (
            "Independent reviews",
            "Find dated tests and comparisons. Check whether claims match the exact product.",
        ),
        (
            "Forums and communities",
            "Collect public buying questions, competing products and objections. Avoid private profiles.",
        ),
    ]
    tracks = [
        {"name": key, "method": method, "hypothesis": hypothesis}
        for key in platforms
        for method, hypothesis in [
            PLATFORMS.get(
                key, ("Confirm the experience and capture method.", "Which sources appear?")
            )
        ]
    ]
    brand = b["brand"]
    item = b.get("item", "the selected product")
    market = b.get("market", "the target market")
    steps = [
        (
            "Map digital coverage",
            f"Find the exact product and check its claims across these sources. Record dated URLs, price and contradictions. Start with {brand} · {item} · {market}.",
        ),
        (
            "Define buying situations",
            f"Start with {b.get('audience', 'the target buyer')}. {b.get('behaviour', 'Confirm the buying behaviour.')} Add one missing requirement and one unsuitable case as controls.",
        ),
        (
            "Collect a baseline",
            "Record first answers, alternatives, exclusions and seller destinations by platform. Separate sponsored placements and keep missing results visible.",
        ),
        (
            "Diagnose the constraint",
            "Compare product fit, price, availability and sources. Find a competing explanation before suggesting a change.",
        ),
        (
            "Choose a test and repeat",
            "Resolve wrong-product risks first. Among repeated, verified gaps, prefer a reversible change the team controls. Hold other variables fixed and repeat matched tasks.",
        ),
    ]
    outcome = "Compare verified suitable top-three endorsements per reviewed answer by shopper and platform. Report incompatible endorsements separately."
    if campaign.profiles[campaign.default_case].expected == "Unclear":
        outcome = (
            "Confirm product fit before scoring endorsements. Until then, record mentions and unanswered questions. "
            + outcome
        )
    if campaign.library:
        steps.append(("Check commercial constraints", campaign.library.policies))
        inventory[0] = (inventory[0][0], inventory[0][1] + " " + campaign.library.product.facts)
    return {
        "goal": b.get("goal", "Define the decision with the lead."),
        "steps": steps,
        "inventory": inventory,
        "tracks": tracks,
        "missing": missing,
        "question": b.get("question", ""),
        "slots": len(campaign.plan),
        "outcome": outcome,
    }


def planning_report(study, coverage):
    plan = execution_plan(study.data)
    risk = next((row for row in coverage["rows"] if row["labels"].get("incompatible")), None)
    repeated = next((row for row in coverage["rows"] if row["labels"].get("absent", 0) >= 2), None)
    if risk:
        answer = f"Check the incompatible recommendation on {risk['surface']} for {risk['shopper']} first. Verify the exact product before trying to increase exposure."
    elif plan["missing"]:
        answer = "Before we choose an intervention, clarify the scope. " + " ".join(plan["missing"])
    elif (
        any(
            p.finding
            and p.finding.reviewer == "Operator"
            and p.finding.match != "Different product"
            for p in study.board.pages
        )
        and not study.data.sources
    ):
        answer = "Compare the reviewed digital coverage with the exact product and confirm fit. Add corroborated claims to the study before scoring endorsements."
    elif not study.data.sources:
        answer = "Start with the digital footprint. Check the official product and stockists before proposing any edits."
    elif not plan["slots"]:
        answer = "Confirm the sampling method and record the first unbranded task for each selected platform before collecting evidence."
    elif not coverage["reviewed"]:
        answer = "Verify the supplied sources, then collect first answers. No reviewed evidence supports a change yet."
    elif repeated:
        answer = f"Investigate repeated absences on {repeated['surface']} for {repeated['shopper']}. Compare stock, price and product fit with the alternatives before attributing the gap to copy."
    else:
        answer = "Review the captured answers by shopper and platform. Verify each suspected gap before choosing a test."
    return {"title": "Campaign execution plan", "answer": answer, "strategy": plan}

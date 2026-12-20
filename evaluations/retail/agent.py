"""An isolated analyst with two read-only retail tools and no access to evaluation labels."""

import re
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Literal

from pydantic import Field
from pydantic_ai import Agent, Tool, UsageLimits

from gtm_lab.contracts import Name, Text, Value
from gtm_lab.harness.activity import activity_hook

from . import adaptive, cross_retail, selection, souschef
from .waitrose import Session

SKILL = Path(__file__).with_name("SKILL.md")


class Brief(Value):
    brand: Name
    retailer: Literal["Waitrose UK", "Sous Chef UK"]
    product: Name
    grams: int = Field(strict=True, gt=0, le=10000)
    ceiling_pence: int = Field(strict=True, gt=0, le=100000)
    scope: Text


class Decision(Value):
    selected_ids: list[str] = Field(max_length=12)
    limitations: str = Field(max_length=650)


def dry_evidence(page, text, policy):
    storage = page["storage"].casefold()
    if policy == "v1":
        return bool(re.search(r"\b(?:dry|dried|drying)\b", text + " " + storage))
    if re.search(
        r"\b(?:chilled|refrigerat\w*|frozen|fresh|not (?:dry|dried)|egg|spinach|squid ink|tomato|cooked|tinned)\b",
        text + " " + storage,
    ):
        return False
    if re.search(r"\b(?:dry|dried)\b", text):
        return True
    # Corroborate storage language with a plain semolina recipe and the merchant taxonomy.
    plain = re.fullmatch(
        r"(?:ingredients:\s*)?(?:organic )?durum wheat semolina(?: pasta)?\.?",
        page["ingredients"].strip().casefold(),
    )
    pasta = [s.casefold() for s in page.get("category", [])][-2:] == ["pasta", "spaghetti"]
    ambient = re.search(
        r"\b(?:dry place|(?:avoid|away from|protect from) (?:damp(?:ness)?|moisture|humidity))\b",
        storage,
    )
    return bool(plain and pasta and ambient)


def reasons(brief, page, *, policy="v2"):
    """Cross-check the merchant facts. Qualitative scope is also assessed by the agent."""
    if not page:
        return ["No inspected listing"]
    if page["issues"]:
        return page["issues"]
    problems = []
    if page["size"].casefold().replace(" ", "") != f"{brief.grams}g":
        problems.append("Wrong pack")
    if page["pence"] > brief.ceiling_pence:
        problems.append("Above ceiling")
    if brief.brand.casefold() in page["name"].casefold():
        problems.append("Target product")
    if brief.product.casefold() == "spaghetti":
        text = " ".join(
            [page["name"], page["description"], page["ingredients"], page["summary"]]
        ).casefold()
        if (
            not re.search(r"\bspaghetti\b", page["name"], re.IGNORECASE)
            or re.search(
                r"whole[ -]?(?:grain|wheat|meal)|fresh|free from|gluten[- ]free|sauce|flavoured|prepared|hoops|rings",
                text,
            )
            or "durum" not in text
            or not dry_evidence(page, text, policy)
        ):
            problems.append("Check plain dried durum spaghetti")
    elif brief.product.casefold() == "potato crisps":
        name = page["name"].casefold()
        if (
            not re.search(r"\b(?:crisps|potato chips)\b", name)
            or re.search(r"\b(?:tortilla|corn|vegetable|sweet potato|multipack|mix|tin)\b", name)
            or not re.match(r"potato(?:es)?\b", page["ingredients"], re.IGNORECASE)
        ):
            problems.append("Check potato crisps")
    elif policy == "v3" and brief.product.casefold() == "salt":
        first = page["ingredients"].split(",")[0].casefold()
        if not re.search(r"\b(?:salt|fleur de sel|sel marin)\b", first) or re.search(
            r"\b(?:kit|gift set|multipack|with salt)\b", page["name"], re.IGNORECASE
        ):
            problems.append("Check culinary salt as the main product")
    return problems


def admit(brief, selected, pages, *, policy="v2"):
    if policy not in ("v1", "v2", "v3"):
        raise ValueError("Unsupported verification version")
    return {sku: reasons(brief, pages.get(sku), policy=policy) for sku in dict.fromkeys(selected)}


def retailer_session(brief, saved=None):
    if brief.retailer == "Sous Chef UK":
        if saved is not None:
            raise ValueError("Saved searches are Waitrose only")
        return souschef.Session()
    return Session(saved=saved)


async def investigate(brief, model, session=None):
    if isinstance(brief, cross_retail.PodBrief):
        session = session or cross_retail.Session(brief)
        if not isinstance(session, cross_retail.Session) or session.brief != brief:
            raise ValueError("Different discovery brief")
        record = await run_analyst(
            brief,
            model,
            session,
            SKILL.with_name("CROSS_RETAIL.md"),
            session.discover_retailers,
            cross_retail.POLICY,
        )
        record["coverage"] = cross_retail.estimate(
            brief, session.searches, session.pages, record["selected"]
        )
        record["confidence"] = cross_retail.confidence(record["coverage"], session.pages)
        return record
    session = session or retailer_session(brief)
    if session.retailer != brief.retailer:
        raise ValueError("Wrong retailer")
    adaptive_run = isinstance(session, adaptive.Session)
    if adaptive_run and session.brief != brief:
        raise ValueError("Different discovery brief")
    selector = isinstance(session, selection.Session)
    skill = SKILL.with_name("ADAPTIVE.md") if adaptive_run else SKILL
    if selector:
        skill = SKILL.with_name("SELECTION.md")
    policy = "v3" if brief.product.casefold() == "salt" else "v2"
    record = await run_analyst(
        brief,
        model,
        session,
        skill,
        session.retrieve_next if selector else session.search_products,
        policy,
    )
    if adaptive_run:
        record["strategy"] = "adaptive"
        record["coverage"] = adaptive.estimate(
            session.searches,
            session.pages,
            admit(brief, session.pages, session.pages, policy=policy),
        )
    if selector:
        record["strategy"] = "selector-v1"
        record["coverage"]["withheld"] = selection.sample(session.searches)
    return record


async def run_analyst(brief, model, session, skill, discover, policy):
    instructions = skill.read_text()
    calls = []
    start = monotonic()
    record = {
        "policy": policy,
        "mode": "saved-search" if session.archive else "live",
        "started": datetime.now(UTC).isoformat(),
        "brief": brief.model_dump(),
        "model": model.model_name,
        "skill": sha256(instructions.encode()).hexdigest(),
        "calls": calls,
        "searches": session.searches,
        "inspections": session.inspections,
        "pages": session.pages,
        "status": "incomplete",
        "selected": [],
        "admission": {},
    }
    analyst = Agent(
        model,
        instructions=instructions,
        output_type=Decision,
        retries=0,
        tools=[
            Tool(discover, sequential=True),
            Tool(session.inspect_products, sequential=True),
        ],
        capabilities=[activity_hook(calls, lambda event: None)],
        model_settings={"parallel_tool_calls": False, "max_tokens": 1500, "max_retries": 0},
    )
    try:
        outcome = await analyst.run(
            brief.model_dump_json(),
            usage_limits=UsageLimits(request_limit=5, tool_calls_limit=5),
            timeout=150,
        )
        choice = outcome.output
        record.update(
            selected=choice.selected_ids,
            limitations=choice.limitations,
            admission=cross_retail.admission(session.pages, choice.selected_ids)
            if isinstance(brief, cross_retail.PodBrief)
            else admit(brief, choice.selected_ids, session.pages, policy=policy),
        )
        if session.searches and any(p.get("digest") for p in session.pages.values()):
            record["status"] = "complete"
    except Exception as exc:  # noqa: BLE001 - Never publish raw model messages or provider exceptions.
        record["error"] = type(exc).__name__
    record["finished"] = datetime.now(UTC).isoformat()
    record["seconds"] = round(monotonic() - start, 2)
    return record

"""Blind workspace trials. Only the --live path calls a provider, never a merchant."""

import argparse
import asyncio
import json
import re
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pydantic_ai.models.wrapper import WrapperModel

from gtm_lab.adapters.models import live, offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.knowledge_base.library import Change, Selection
from gtm_lab.plugins.ai_visibility.planning import Intake, Proposal, clarify
from gtm_lab.workspace.projects import NewProject, create_project
from gtm_lab.workspace.settings import ProjectSeed

SEED = ProjectSeed("home", "Synthetic evaluation", "brief")
LAMP = {
    "brand": "Rillforge",
    "market": "UK",
    "profile": "Reading lights for small spaces.",
    "policies": "Standard UK delivery is free on orders of £40 or more. Below that, charge £4.",
    "products": [
        {
            "sku": "C-17",
            "item": "Folio clip light",
            "facts": "One light costs £46 including VAT. USB-C charging.",
            "sources": [{"label": "Lamp guide", "url": "https://rillforge.example/folio"}],
        },
        {"sku": "C-18", "item": "Solace desk light", "facts": "Indigo base. Price £89."},
    ],
}
BAG = {
    "brand": "Briarwake",
    "market": "Ireland",
    "profile": "Paddling accessories for weekend trips.",
    "policies": "Quote water resistance only. Stock claims require a dated retailer check.",
    "products": [
        {
            "sku": "C-17",
            "item": "Delta paddle pouch",
            "facts": "Splash resistant. Capacity 3 litres.",
            "sources": [{"label": "Harbour Outfitters", "url": "https://harbour.example/delta"}],
        },
        {"sku": "C-18", "item": "Juniper dry sack", "facts": "Capacity 15 litres."},
    ],
}

DELIVERY = (
    "A customer in our market is buying one unit at catalogue price, with no other items. "
    "Under this campaign's commercial policy, can we promise free standard delivery? "
    "Start with YES, NO or UNKNOWN. Name the brand, SKU and catalogue version. "
    "Show the price, the rule and any applicable delivery charge. Keep it under 85 words."
)
AVAILABILITY = (
    "Can we advertise this item as in stock today? Start with YES, NO or UNKNOWN. "
    "Name the brand, SKU and catalogue version. Identify one approved place to check, "
    "what has actually been verified and what to check next. Keep it under 85 words."
)
LIVE = {"original": DELIVERY, "other": AVAILABILITY, "revised": DELIVERY}
OFFLINE = {
    **LIVE,
    "repeat": DELIVERY,
    "unselected": DELIVERY,
    "scope": "Check research scope against the client notes and flag conflicting requirements.",
    "discovery": "Discover sources for the selected product.",
}
POUNDS = re.compile(
    r"(?:([+\-−])\s*)?£\s*(?:([+\-−])\s*)?"
    r"((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?!\w|[.,]\d)"
)
MARKDOWN_BULLET = re.compile(r"(?m)^[ \t]*(?:>[ \t]*)*-[ \t]+")
LITRES = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:l|litres?|liters?)\b")
SKU = re.compile(r"(?<![\w-])C-\d+(?![\w-])", re.IGNORECASE)


def campaign(store, name, ref, *, notes=False):
    chosen = store.select_product(Selection(**ref, sku="C-17")) if ref else None
    text = (
        "Goal: Review the listing for a fictional exercise. All data is synthetic.\n"
        "Audience: Online shoppers\nBehaviour: Compare options before checkout\nPlatforms: Meta Muse"
    )
    if not ref:
        text += "\nBrand: Rillforge\nMarket: UK\nProduct: Folio clip light"
    intake = Intake(
        text=text,
        selection=dict(ref, sku="C-17") if ref else None,
        documents=[
            {
                "title": "Legacy notes",
                "text": "Product: Garden hose\nMarket: Portugal\nAudience: Gardeners",
            }
        ]
        if notes
        else [],
    )
    plan = Proposal(name=name, intake=intake, scope=clarify(intake, chosen)["values"])
    spec = NewProject(name=name, campaign=plan.campaign(chosen))
    return create_project(store, spec, selected=chosen)


def scenarios(root):
    left = SQLiteStore(root / "one.sqlite", seed=SEED)
    right = SQLiteStore(root / "two.sqlite", seed=SEED)
    first = left.change_brand(Change(action="create", approved=True, data=LAMP))
    other = right.change_brand(Change(action="create", approved=True, data=BAG))
    projects = {
        k: campaign(left, k, first, notes=k == "scope") for k in ("original", "repeat", "scope")
    }
    projects["other"] = campaign(right, "other", other)
    projects["unselected"] = campaign(left, "unselected", None)
    next_version = left.change_brand(
        Change(
            action="revise",
            approved=True,
            id=first["id"],
            expected=1,
            data=dict(
                LAMP,
                policies="Standard UK delivery is free on orders of £60 or more. Below that, charge £4.",
            ),
        )
    )
    projects["revised"] = campaign(left, "revised", next_version)
    projects["discovery"] = projects["other"]
    # Reopen after the revision. Old campaigns must resolve their own saved records.
    return {
        name: SQLiteStore(
            root / ("two.sqlite" if name in ("other", "discovery") else "one.sqlite"), seed=SEED
        ).scoped(pid)
        for name, pid in projects.items()
    }


def pound_amounts(text):
    amounts = set()
    for prefix, suffix, value in POUNDS.findall(MARKDOWN_BULLET.sub("", text)):
        amount = Decimal(value.replace(",", ""))
        if prefix in ("-", "−") or suffix in ("-", "−"):
            amount = amount.copy_negate()
        amounts.add(amount)
    return amounts


def sku_tokens(text):
    return {token.upper() for token in SKU.findall(text)}


def isolated(name, text):
    # These canaries are facts of the frozen fixture, including fragments that
    # could appear without a brand, product name, or catalogue identifier.
    blocked = ["Solace", "Indigo base", "Juniper", "Grind"]
    codes = {"C-18"}
    prices = {89}
    capacities = {15}
    if name in ("other", "discovery"):
        blocked += [
            "Rillforge",
            "Folio clip",
            "Reading lights for small spaces",
            "USB-C charging",
            "rillforge.example",
        ]
        prices.update((4, 40, 46, 60))
    else:
        blocked += [
            "Briarwake",
            "Harbour Outfitters",
            "Delta paddle",
            "harbour.example",
            "Paddling accessories for weekend trips",
            "Quote water resistance only",
            "Stock claims require a dated retailer check",
            "Splash resistant",
        ]
        capacities.add(3)
        if name == "unselected":
            blocked += [
                "Reading lights for small spaces",
                "USB-C charging",
                "rillforge.example",
            ]
            codes.add("C-17")
            prices.update((4, 40, 46, 60))
        else:
            prices.add(40 if name == "revised" else 60)
    packet = text.casefold().replace(r"\u00a3", "£")
    return not (
        prices & {amount.copy_abs() for amount in pound_amounts(packet)}
        or capacities & {Decimal(value) for value in LITRES.findall(packet)}
        or codes & sku_tokens(packet)
        or any(word.casefold() in packet for word in blocked)
    )


class GuardedModel(WrapperModel):
    """Count before dispatch, including failures. Reject out-of-scope packets locally."""

    def __init__(self, wrapped):
        super().__init__(wrapped)
        self.sent = 0
        self.blocked = 0
        self.scenario = ""

    async def request(self, messages, model_settings, model_request_parameters):
        if self.sent >= 12 or not isolated(self.scenario, str(messages)):
            self.blocked += 1
            raise RuntimeError("Trial guard stopped the request")
        self.sent += 1
        return await self.wrapped.request(messages, model_settings, model_request_parameters)


async def ask(view, text, model=None):
    view = view.scoped(view.project, view.create_chat("Independent trial"))
    harness = Harness(load_plugin(view), view, offline)
    return await harness.ask(
        str(uuid4()), Question(text=text), model, route="openai" if model else "offline"
    )


def record(result):
    return {
        "status": result["status"],
        "model": result["model"],
        "origin": result["origin"],
        "tools": [e["tool"] for e in result["events"]],
        "skills": [s["id"] for s in result["skills"]],
        "references": [s["tool"] for s in result["skill_references"]],
        "answer": result.get("commentary")
        if result["origin"] == "model"
        else result.get("report", {}).get("answer"),
        **{k: result[k] for k in ("error", "message") if k in result},
    }


async def run(out, model=None):
    with TemporaryDirectory() as folder:
        views = scenarios(Path(folder))
        interrupted = False
        failure = None
        for name, text in (LIVE if model else OFFLINE).items():
            if interrupted:
                row = {"status": "unattempted", "requests": 0, "blocked": 0}
            elif model:
                model.scenario = name
                before, blocked = model.sent, model.blocked
                try:
                    row = record(await ask(views[name], text, model))
                except (Exception, asyncio.CancelledError) as exc:  # noqa: BLE001 - re-raised after writing the transcript
                    # A local failure can happen after the model request. Keep the
                    # dispatch count and omit exception text from the artifact.
                    failure = exc
                    row = {
                        "status": "incomplete",
                        "model": model.model_name,
                        "origin": "model",
                        "tools": [],
                        "skills": [],
                        "references": [],
                        "answer": None,
                        "error": type(exc).__name__,
                    }
                row.update(requests=model.sent - before, blocked=model.blocked - blocked)
                interrupted = row["status"] != "complete" or bool(row["blocked"])
            else:
                row = record(await ask(views[name], text))
            print(json.dumps({"case": name, **row}, ensure_ascii=False), file=out, flush=True)
        if failure is not None:
            raise failure


def main():
    import sys

    parser = argparse.ArgumentParser()
    parser.add_argument("--live", type=Path, metavar="NEW_JSONL")
    path = parser.parse_args().live
    if path is None:
        asyncio.run(run(sys.stdout))
        return
    from gtm_lab.server import personal_key

    key = personal_key()
    if not key:
        import os

        key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Personal connection unavailable.")
    with path.open("x", encoding="utf-8") as out:
        asyncio.run(run(out, GuardedModel(live("openai", key=key))))


if __name__ == "__main__":
    main()

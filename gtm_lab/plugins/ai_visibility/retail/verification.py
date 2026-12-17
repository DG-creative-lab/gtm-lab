"""Continue a sealed UK pod study. The analyst chooses priorities, never URLs or verdicts."""

import argparse
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from pydantic import Field
from pydantic_ai import Agent, Tool, UsageLimits

from gtm_lab.contracts import Value
from gtm_lab.harness.activity import activity_hook

from .. import uk_scan
from . import compatibility, waitrose
from . import cross_retail as cr
from .agent import Decision

BASE = Path(__file__).resolve().parents[4] / "evaluations/retail_run.json"
DIGEST = "da97d4f45c564a07cf58ccd8b179fb7cde19d4ac5da7101625ff4a509261e5ad"
SKILL = Path(__file__).with_name("VERIFICATION.md")
GAP = "Original line unconfirmed"


def baseline():
    raw = BASE.read_bytes()
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected baseline")
    return json.loads(raw)


class FollowUp(Decision):
    selected_ids: list[str] = Field(max_length=16)


class Batch(Value):
    listings: list[str] = Field(max_length=4)
    sources: list[str] = Field(max_length=2)
    objective: str = Field(min_length=1, max_length=400)


class Session:
    def __init__(self, reader=uk_scan._read_html):
        self.base = baseline()
        self.brief = cr.PodBrief.model_validate(self.base["brief"])
        self.reader = reader
        self.events = []
        self.pages = {}
        self.checks = {}
        self.items = {}
        self.cards = {c["id"]: c for s in self.base["searches"] for c in s["cards"]}
        for offer in self.base["coverage"]["offers"]:
            if offer["state"] == "Uninspected":
                kind = "L"
            elif GAP in offer["issues"] and offer["gtin"] in compatibility.ROUTES:
                kind = "C"
            else:
                continue
            index = 1 + sum(i.startswith(kind) for i in self.items)
            self.items[f"{kind}{index}"] = offer["id"]

    def pending(self):
        return [k for k in self.items if k not in self.pages and k not in self.checks]

    def queue(self):
        rows = []
        for handle in self.pending():
            key = self.items[handle]
            card = self.cards[key]
            row = {
                "id": handle,
                "shop": key.split(":")[0],
                "name": card["name"],
                "price": card["price"],
            }
            if handle.startswith("C"):
                route = compatibility.ROUTES[self.base["pages"][key]["gtin"]]
                row.update(source=route.publisher, authority=route.kind)
            rows.append(row)
        return rows

    def required(self):
        return {
            kind: min(limit, sum(k.startswith(kind) for k in self.pending()))
            for kind, limit in (("L", 4), ("C", 2))
        }

    def _read(self, handle):
        key = self.items[handle]
        if handle.startswith("C"):
            page = self.base["pages"][key]
            route = compatibility.ROUTES[page["gtin"]]
            try:
                return compatibility.check(page, self.reader(route.url))
            except cr.ERRORS as exc:
                return {
                    "source": route.url,
                    "publisher": route.publisher,
                    "support": "failed",
                    "reason": waitrose.failure(exc),
                }
        card = self.cards[key]
        try:
            return cr.verify(self.brief, card, self.reader(card["url"]))
        except cr.ERRORS as exc:
            return {"id": key, "url": card["url"], "issues": [waitrose.failure(exc)]}

    def apply(self, batch, *, saved=None):
        need = self.required()
        chosen = batch.listings + batch.sources
        if (
            not chosen
            or len(self.events) >= 3
            or len(set(chosen)) != len(chosen)
            or not set(chosen) <= set(self.pending())
            or any(
                len(ids) != need[k] or any(not i.startswith(k) for i in ids)
                for k, ids in (("L", batch.listings), ("C", batch.sources))
            )
        ):
            raise ValueError("Select exactly the requested counts of distinct pending IDs.")
        self.events.append(batch.model_dump())
        if saved is None:
            with ThreadPoolExecutor(max_workers=3) as pool:
                facts = list(pool.map(self._read, chosen))
        else:
            facts = [saved[k] for k in chosen]
        for handle, fact in zip(chosen, facts, strict=True):
            if handle.startswith("C"):
                self.checks[handle] = fact
            else:
                self.pages[handle] = fact
        return {h: self.finding(h) for h in chosen}

    def verify_batch(self, listings: list[str], sources: list[str], objective: str) -> dict:
        """Inspect pending L listings and C compatibility sources together. Return checks and remaining IDs."""
        try:
            batch = Batch(listings=listings, sources=sources, objective=objective)
            results = self.apply(batch)
        except ValueError:
            return {
                "error": "Use the exact counts, valid remaining IDs and a short objective.",
                "required": self.required(),
                "pending": self.pending(),
            }
        return {"results": results, "required": self.required(), "pending": self.pending()}

    def finding(self, h):
        if h in self.pages:
            page = self.pages[h]
            return {k: v for k, v in page.items() if k not in ("url", "digest", "id")}
        page = self.base["pages"][self.items[h]]
        check = self.checks[h]
        issues = list(page["issues"])
        if check["support"] == "confirmed":
            route = compatibility.ROUTES[page["gtin"]]
            if (
                check["source"] != route.url
                or check.get("gtin") != page["gtin"]
                or not check.get("digest")
                or not check.get("claim")
                or route.kind != "brand"
            ):
                raise ValueError("Unsupported compatibility claim")
            issues.remove(GAP)
        return {
            "name": page["name"],
            "support": check["support"],
            "reason": check["reason"],
            "issues": issues,
            "pence": page["pence"],
        }

    def report(self, selected):
        pages = deepcopy(self.base["pages"])
        accepted = list(self.base["selected"])
        eligible = []
        for handle in [*self.pages, *self.checks]:
            key = self.items[handle]
            result = self.finding(handle)
            if handle in self.pages:
                pages[key] = self.pages[handle]
            elif not result["issues"]:
                pages[key].update(original=True, issues=[])
            if not result["issues"] and pages[key].get("digest"):
                eligible.append(handle)
                if handle in selected:
                    accepted.append(key)
        coverage = cr.project_offers(self.brief, self.base["searches"], pages, accepted)
        return {
            "eligible": eligible,
            "unsupported": sorted(set(selected) - set(eligible)),
            "verified": coverage["verified"],
            "inspected": coverage["inspected"],
            "sources": coverage["sources"],
            "confidence": cr.confidence(coverage, pages),
        }


def fresh(base, now):
    return timedelta(0) <= now - datetime.fromisoformat(base["finished"]) <= timedelta(days=1)


async def investigate(model, session, *, now=None):
    started = now or datetime.now(UTC)
    if not fresh(session.base, started) or session.events:
        raise ValueError("Use a fresh session within one day of the initial offer reads")
    calls = []
    instructions = SKILL.read_text()
    record = {
        "baseline": DIGEST,
        "started": started.isoformat(),
        "model": model.model_name,
        "policy": cr.POLICY,
        "skill": sha256(instructions.encode()).hexdigest(),
        "calls": calls,
        "batches": session.events,
        "pages": session.pages,
        "checks": session.checks,
        "selected": [],
        "status": "incomplete",
    }
    analyst = Agent(
        model,
        instructions=instructions,
        output_type=FollowUp,
        retries=0,
        tools=[Tool(session.verify_batch, sequential=True)],
        capabilities=[activity_hook(calls, None)],
        model_settings={"parallel_tool_calls": False, "max_tokens": 1500, "max_retries": 0},
    )
    prompt = {
        "brief": session.base["brief"],
        "verified_by_retailer": {
            s["shop"]: s["verified"] for s in session.base["coverage"]["sources"]
        },
        "queue": session.queue(),
        "required": session.required(),
    }
    try:
        outcome = await analyst.run(
            json.dumps(prompt),
            usage_limits=UsageLimits(request_limit=5, tool_calls_limit=5),
            timeout=150,
        )
        record.update(selected=outcome.output.selected_ids, limitations=outcome.output.limitations)
        if not session.pending():
            record["status"] = "complete"
    except Exception as exc:  # noqa: BLE001
        record["error"] = type(exc).__name__
    record["report"] = session.report(record["selected"])
    record["finished"] = datetime.now(UTC).isoformat()
    return record


def main():
    from gtm_lab.adapters.models import live
    from gtm_lab.server import personal_key

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-paid", action="store_true", required=True)
    args = parser.parse_args()
    key = personal_key()
    if not key:
        parser.error("Personal connection unavailable")
    with args.output.open("x") as out:
        run = asyncio.run(investigate(live("openai", key=key), Session()))
        json.dump(run, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(
        run["status"],
        len(run["calls"]),
        "requests",
        len(run["pages"]),
        "listings",
        len(run["checks"]),
        "sources",
    )


if __name__ == "__main__":
    main()

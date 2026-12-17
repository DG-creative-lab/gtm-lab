"""Operator-only search for additional sources. Only search metadata can grant a page read."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path

from gtm_lab.adapters.models import MODEL_ID

from . import cross_retail as cr
from . import public_product as public
from . import verification, waitrose
from .shelves import ROUTES

SKILL = Path(__file__).with_name("SOURCE_DISCOVERY.md")
PARENT = "8df116c5d9e3839a2d012c19c46843007b3bb1c1fbd235a3b18e439a61080a7c"
PASSES = (
    "Find alternative UK retailers for exact products from the supplied set. Prefer UK product pages with GBP prices and barcodes.",
    "Find official manufacturers' product pages for the same products. Include a home compostable candidate if possible.",
    "Fill the remaining UK seller gap. Try different products or merchants using previous outcomes. Include other suitable UK decaf ten-packs if exact ones are scarce.",
)
EXCLUDED = {public.host(value[1]) for value in ROUTES.values()}


def catalogue():
    base = verification.baseline()
    raw = verification.BASE.with_name("followup.json").read_bytes()
    if sha256(raw).hexdigest() != PARENT:
        raise ValueError("Different verification run")
    run = json.loads(raw)
    pages = [base["pages"][i] for i in base["selected"]]
    pages.extend(run["pages"][k] for k in run["selected"] if k in run["pages"])
    targets = {
        p["gtin"]: {k: p[k] for k in ("brand", "name", "gtin")}
        for p in pages
        if p["id"].startswith("maxi:")
    }
    if len(targets) != 13 or "" in targets or run["report"]["verified"] != 15:
        raise ValueError("Different sample")
    return base["brief"], targets


def metadata(response):
    """Never parse URL-like strings in the analyst's prose as retrieved sources."""
    searches = []
    citations = []
    results = []
    for item in response.get("output", []):
        if item["type"] == "web_search_call":
            action = item.get("action") or {}
            queries = action.get("queries") or [action.get("query")]
            searches.append(
                {
                    "action": action.get("type"),
                    "queries": [q[:180] for q in queries if isinstance(q, str)][:6],
                }
            )
            if item.get("status") == "completed":
                results.extend(
                    s.get("url") for s in action.get("sources", []) if s.get("type") == "url"
                )
        elif item["type"] == "message":
            for content in item.get("content", []):
                citations.extend(
                    a.get("url")
                    for a in content.get("annotations", [])
                    if a.get("type") == "url_citation"
                )
    return searches, citations, results


def candidates(citations, results):
    found = {}
    for label, raws in (("citation", citations), ("search result", results)):
        for raw in raws:
            try:
                url = public.product_link(raw)
            except (ValueError, TypeError):
                continue
            if any(
                public.host(url) == name or public.host(url).endswith("." + name)
                for name in EXCLUDED
            ):
                continue
            found.setdefault(url, label)
    return [{"url": u, "via": kind} for u, kind in list(found.items())[:36]]


def choose(leads, prior):
    """Spend up to four reads per round. Prefer untouched hosts and cited pages."""
    used = {row["url"] for row in prior}
    sites = {public.host(u) for u in used}
    picks = []
    for fresh in (True, False):
        for lead in leads:
            url = lead["url"]
            name = public.host(url)
            if len(picks) == 4:
                return picks
            if url in used or (fresh and name in sites):
                continue
            if sum(public.host(p) == name for p in used) >= 2:
                continue
            used.add(url)
            sites.add(name)
            picks.append(url)
    return picks


def inspect(url, targets, reader):
    try:
        return {"url": url, **public.facts(url, reader(url), targets)}
    except (*cr.ERRORS, HTTPException, OverflowError) as exc:
        return {"url": url, "issues": [waitrose.failure(exc)]}


def report(pages, targets):
    matched = {p["gtin"] for p in pages if p.get("gtin") in targets}
    qualified = {
        p["gtin"] for p in pages if not p["issues"] and p.get("digest") and p.get("gtin") in targets
    }
    return {
        "attempted": len(pages),
        "read": sum(bool(p.get("digest")) for p in pages),
        "hosts": len({public.host(p["url"]) for p in pages if p.get("digest")}),
        "matched": sorted(matched),
        "alternatives": sorted(qualified),
        "dependent": len(targets) - len(qualified),
    }


def live_search(client, skill, payload):
    return client.responses.create(
        model=MODEL_ID,
        store=False,
        instructions=skill,
        input=json.dumps(payload, ensure_ascii=False),
        tools=[{"type": "web_search", "user_location": {"type": "approximate", "country": "GB"}}],
        include=["web_search_call.action.sources"],
        max_tool_calls=2,
        tool_choice="required",
        reasoning={"effort": "low"},
        max_output_tokens=1500,
    ).model_dump(exclude_none=True)


def investigate(search, reader=public.fetch):
    brief, targets = catalogue()
    skill = SKILL.read_text()
    pages = []
    rounds = []
    run = {
        "parent": PARENT,
        "skill": sha256(skill.encode()).hexdigest(),
        "started": datetime.now(UTC).isoformat(),
        "model": MODEL_ID,
        "rounds": rounds,
        "pages": pages,
        "status": "incomplete",
    }
    for task in PASSES:
        payload = {
            "brief": brief,
            "products": list(targets.values()),
            "goal": task,
            "previous": [
                {
                    "domain": public.host(p["url"]),
                    "matched": p.get("gtin") in targets,
                    "issues": p["issues"],
                }
                for p in pages
            ],
        }
        event = {"task": task, "searches": [], "leads": [], "chosen": []}
        rounds.append(event)
        try:
            response = search(skill, payload)
            searches, cited, results = metadata(response)
            usage = response.get("usage") or {}
            event.update(
                searches=searches,
                input=usage.get("input_tokens"),
                output=usage.get("output_tokens"),
            )
            if len(searches) > 2:
                raise ValueError("Unexpected provider tool count")
            if not searches or not any(
                i.get("type") == "web_search_call" and i.get("status") == "completed"
                for i in response["output"]
            ):
                event["error"] = "No completed web search"
                continue
            event["leads"] = candidates(cited, results)
            urls = choose(event["leads"], pages)
            event["chosen"] = urls
            with ThreadPoolExecutor(max_workers=3) as pool:
                pages.extend(pool.map(lambda url: inspect(url, targets, reader), urls))
        except Exception as exc:  # noqa: BLE001
            event["error"] = type(exc).__name__
            break
    if len(rounds) == len(PASSES) and all("error" not in r for r in rounds) and pages:
        run["status"] = "complete"
    run["report"] = report(pages, targets)
    run["finished"] = datetime.now(UTC).isoformat()
    return run


def main():
    from openai import OpenAI

    from gtm_lab.server import personal_key

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", required=True, action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    key = personal_key()
    if not key:
        parser.error("Personal connection unavailable")
    with (
        args.output.open("x") as out,
        OpenAI(
            api_key=key, base_url="https://api.openai.com/v1", timeout=75, max_retries=0
        ) as client,
    ):
        run = investigate(lambda skill, payload: live_search(client, skill, payload))
        json.dump(run, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(run["status"], run["report"], [r.get("error") for r in run["rounds"]])
    if run["status"] != "complete":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

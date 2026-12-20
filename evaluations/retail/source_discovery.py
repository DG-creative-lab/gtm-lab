"""Operator-only search for additional sources. Only search metadata can grant a page read."""

import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit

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


def candidates(results):
    """Only the trusted search adapter supplies links, never model output."""
    found = {}
    for raw in results[:60]:
        try:
            url = public.product_link(raw)
        except (ValueError, TypeError):
            continue
        name = public.host(url)
        path = urlsplit(url).path.lower()
        if any(name == site or name.endswith("." + site) for site in EXCLUDED):
            continue
        if re.search(
            r"/(?:comments|features|blog|explore|reviews|s|home-living|news|tag)/|\.(?:pdf|jpg|png)$",
            path,
        ):
            continue
        if not re.search(r"deca|dek\b|/products?/|/p/|capsul|nespresso", path):
            continue
        found.setdefault(url, None)
    return list(found)[:36]


def priority(url, manufacturer, targets):
    path = urlsplit(url).path.lower()
    brand = public.brand_hint(url, targets)
    return (
        bool(brand) if manufacturer else public.uk_route(url),
        bool(re.search(r"decaf|deca-|dek\b", path)),
        bool(re.search(r"(?<!\d)10(?!\d)", path)),
        "/products/" in path,
    )


def choose(leads, prior, task, targets, *, replay=False):
    """Spend up to four reads per round. Prefer untouched hosts and product-specific paths."""
    used = {row["url"] for row in prior}
    sites = {public.host(u) for u in used}
    picks = []

    def rank(url):
        policy = priority if replay else product_priority
        return policy(url, task == PASSES[1], targets)

    ranked = sorted(
        (url for url in leads if replay or rank(url)[1] or rank(url)[3]), key=rank, reverse=True
    )
    for fresh in (True, False):
        for url in ranked:
            name = public.host(url)
            if len(picks) == 4:
                return picks
            if url in used or (fresh and name in sites and (replay or not rank(url)[0])):
                continue
            if sum(public.host(p) == name for p in used) >= 2:
                continue
            used.add(url)
            sites.add(name)
            picks.append(url)
    return picks


def product_priority(url, manufacturer, targets):
    """Second policy. Prioritise exact decaf lines before diversifying domains."""
    path = urlsplit(url).path.lower()
    role, decaf, ten, product = priority(url, manufacturer, targets)
    specific = bool(ten and decaf and not re.search(r"\d+x\d+|bundle|multipack", path))
    return specific, decaf, role, product


def reserve(rounds, pages, targets):
    """Two diagnostic checks from unused leads. No new searches or automatic reads."""
    used = {p["url"] for p in pages}
    picks = []
    for event in rounds[1:]:
        manufacturer = event["task"] == PASSES[1]
        ranked = sorted(
            event["leads"],
            key=lambda url: product_priority(url, manufacturer, targets),
            reverse=True,
        )
        for url in ranked:
            if url in used or not product_priority(url, manufacturer, targets)[0]:
                continue
            if sum(public.host(p) == public.host(url) for p in used) >= 2:
                continue
            used.add(url)
            picks.append(url)
            break
    return picks[: min(2, max(0, 12 - len(pages)))]


def inspect(url, targets, reader):
    try:
        return {"url": url, **public.facts(url, reader(url), targets)}
    except (*cr.ERRORS, HTTPException, OverflowError) as exc:
        return {"url": url, "issues": [waitrose.failure(exc)]}


def report(pages, targets):
    matched = {p["gtin"] for p in pages if p.get("digest") and p.get("gtin") in targets}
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


def review_queue(pages, targets):
    """Keep product corroboration, possible brand sites and seller checks distinct."""
    queue = []
    for p in pages:
        hint = public.brand_hint(p["url"], targets)
        match = targets.get(p.get("gtin")) if p.get("digest") else None
        if not p.get("digest"):
            action = "Find another accessible product page"
        elif match and not p["issues"]:
            action = "Check seller ownership and UK fulfilment"
        elif match:
            action = "Resolve the outstanding offer or product checks"
        elif hint:
            action = "Verify brand ownership and exact product identifier"
        else:
            action = "Locate the exact pack barcode"
        queue.append(
            {
                "url": p["url"],
                "possible_brand": hint,
                "matched_product": match,
                "checks": p["issues"],
                "next": action,
            }
        )
    return queue


def plan(client, skill, payload):
    # No hosted tools. The operator's search adapter performs exactly one lookup per round.
    answer = client.responses.create(
        model=MODEL_ID,
        store=False,
        instructions=skill,
        input=json.dumps(payload, ensure_ascii=False),
        reasoning={"effort": "low"},
        max_output_tokens=400,
    )
    return answer.output_text.strip()


def organic(query, key):
    """Optional direct search using the project's UK search adapter."""
    from gtm_lab.adapters import google_answers

    params = {
        "engine": "google",
        "q": query,
        "gl": "uk",
        "hl": "en",
        "location": "London, England, United Kingdom",
        "device": "desktop",
    }
    payload = google_answers.request(params, key)
    google_answers.metadata(payload)
    actual = payload.get("search_parameters") or {}
    if any(actual.get(k) != params[k] for k in ("engine", "q", "hl")) or actual.get("gl") not in (
        "gb",
        "uk",
    ):
        raise ValueError("Mismatched search")
    return [r.get("link") for r in payload.get("organic_results", []) if isinstance(r, dict)]


def lookup(query):
    """JSON Lines bridge to a trusted search host, one result URL per line, null ends the batch."""
    print(json.dumps({"query": query}), flush=True)
    urls = []
    for _ in range(61):
        url = json.loads(sys.stdin.readline(4096))
        if url is None:
            return urls
        if not isinstance(url, str):
            raise TypeError("Expected URL from search adapter")
        urls.append(url)
    raise ValueError("Too many results")


def investigate(planner, search, reader=public.fetch, *, first_query=None):
    brief, targets = catalogue()
    skill = SKILL.read_text()
    pages = []
    rounds = []
    run = {
        "parent": PARENT,
        "skill": sha256(skill.encode()).hexdigest(),
        "started": datetime.now(UTC).isoformat(),
        "model": MODEL_ID,
        "mode": "search-bridge",
        "policy": "product-first",
        "rounds": rounds,
        "pages": pages,
        "status": "incomplete",
    }
    for task in PASSES:
        payload = {
            "brief": brief,
            "products": list(targets.values()),
            "goal": task,
            "previous_queries": [e["query"] for e in rounds],
            "previous": [
                {
                    "domain": public.host(p["url"]),
                    "matched": p.get("gtin") in targets,
                    "issues": p["issues"],
                }
                for p in pages
            ],
        }
        carry = not rounds and first_query is not None
        event = {
            "task": task,
            "planner": "carried" if carry else "model",
            "query": None,
            "leads": [],
            "chosen": [],
        }
        rounds.append(event)
        try:
            query = first_query if carry else planner(skill, payload)
            if not re.fullmatch(r"""[a-zA-Z0-9'".*£®é&:() -]{4,180}""", query) or "://" in query:
                raise ValueError("Expected one plain search query")
            query_key = " ".join(query.casefold().split())
            if not query_key:
                raise ValueError("Expected one plain search query")
            if query_key in {" ".join(q.casefold().split()) for q in payload["previous_queries"]}:
                raise ValueError("Duplicate query")
            event["query"] = query
            results = search(query)
            event["leads"] = candidates(results)
            urls = choose(event["leads"], pages, task, targets)
            event["chosen"] = urls
            with ThreadPoolExecutor(max_workers=3) as pool:
                pages.extend(pool.map(lambda url: inspect(url, targets, reader), urls))
        except Exception as exc:  # noqa: BLE001
            event["error"] = type(exc).__name__
            break
    if len(rounds) == len(PASSES) and all("error" not in r for r in rounds) and pages:
        run["status"] = "complete"
    run["report"] = report(pages, targets)
    run["review"] = review_queue(pages, targets)
    run["finished"] = datetime.now(UTC).isoformat()
    return run


def main():
    from openai import OpenAI

    from gtm_lab.server import personal_key

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", required=True, action="store_true")
    parser.add_argument(
        "--serpapi",
        action="store_true",
        help="Use SERPAPI_KEY for up to three billable searches instead of the JSON Lines bridge",
    )
    parser.add_argument("--first-query", help="Reuse a previously generated query in round one")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    search_key = os.environ.get("SERPAPI_KEY") if args.serpapi else None
    if args.serpapi and not search_key:
        parser.error("SERPAPI_KEY is required for direct search")
    key = personal_key()
    if not key:
        parser.error("Personal connection unavailable")
    with (
        args.output.open("x") as out,
        OpenAI(
            api_key=key, base_url="https://api.openai.com/v1", timeout=75, max_retries=0
        ) as client,
    ):
        run = investigate(
            lambda skill, payload: plan(client, skill, payload),
            (lambda q: organic(q, search_key)) if args.serpapi else lookup,
            first_query=args.first_query,
        )
        if args.serpapi:
            run["mode"] = "serpapi"
        json.dump(run, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(run["status"], run["report"], [r.get("error") for r in run["rounds"]], file=sys.stderr)
    if run["status"] != "complete":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

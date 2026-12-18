"""Validate the decisions, budgets and reported coverage of an adaptive discovery run."""

import re

from gtm_lab.plugins.ai_visibility.retail import selection
from gtm_lab.plugins.ai_visibility.retail.adaptive import CARD_LIMIT, estimate
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, admit
from gtm_lab.plugins.ai_visibility.retail.waitrose import MAX_PAGES, MAX_SEARCHES


def valid_digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def validate(run):
    if run["status"] != "complete" or run.get("strategy") not in {"adaptive", "selector-v1"}:
        raise ValueError("Expected a completed adaptive run")
    selected = run["strategy"] == "selector-v1"
    brief = Brief.model_validate(run["brief"])
    expected = (
        "e71adb8fe0f3330a36f2a06675e7a3d7337ed8b679b13530f785fbc3702d98fb"
        if selected
        else "dd5ea3b848af4cf9d2c272a1f7b5ca88399df15fdaf33ae372417fd0442099d0"
    )
    if run["skill"] != expected:
        raise ValueError("Unexpected adaptive instructions")
    seen = set()
    offered = {}
    events = run["searches"]
    if (
        not 1 <= len(run["calls"]) <= 5
        or len(events) + len(run["inspections"]) > 5
        or len(events) > MAX_SEARCHES
        or len(run["pages"]) > MAX_PAGES
    ):
        raise ValueError("Discovery exceeded the budget")
    for i, event in enumerate(events):
        if selected:
            move = selection.choose(brief, events[:i])
            if move.action == "stop" or (
                event.get("action"),
                event["query"],
                event.get("reason"),
            ) != (move.action, move.query, move.reason):
                raise ValueError("Route differs from selector decision")
        ids = set(event["ids"])
        if len(ids) != len(event["ids"]) or len(ids) > CARD_LIMIT:
            raise ValueError("Card budget or uniqueness failure")
        if event.get("error"):
            if ids or event.get("candidates"):
                raise ValueError("Failed reads cannot supply evidence")
            continue
        query = event["query"]
        if selected and event["action"] == "continue":
            prev = events[i - 1]
            if (
                any(
                    event.get(k) != prev.get(k)
                    for k in ("source", "term", "page", "digest", "routes")
                )
                or event.get("offset") != prev.get("offset", 0) + len(prev["ids"])
                or len(ids) != min(CARD_LIMIT, prev["withheld"])
                or event["withheld"] != prev["withheld"] - len(ids)
                or any(
                    ids.intersection(earlier["ids"])
                    for earlier in events[:i]
                    if earlier.get("digest") == event.get("digest")
                )
            ):
                raise ValueError("Invalid continuation")
        elif query.startswith("route-"):
            route = offered.get(query)
            target = (
                event["term"]
                if event["source"] == "/search"
                else event["source"].removeprefix("/collections/")
            )
            kind = "search" if event["source"] == "/search" else "collection"
            if (
                not route
                or route.get("kind", kind) != kind
                or route["source"] != target
                or route["page"] != event["page"]
            ):
                raise ValueError("Route was not offered")
        elif (
            event["source"] != "/search"
            or event["term"] != query.strip().casefold()
            or event["page"] != 1
        ):
            raise ValueError("Invalid initial search")
        pool = set(event["candidates"])
        if (
            not pool <= ids
            or event["added"] != len(ids - seen)
            or event["overlap"] != len(ids & seen)
            or event["new_candidates"] != len(pool - seen)
            or event["withheld"] < 0
            or not valid_digest(event.get("digest"))
        ):
            raise ValueError("Inconsistent page counts")
        offered = event["routes"]
        seen.update(ids)
    pages = run["pages"]
    inspected = set()
    for batch in run["inspections"]:
        if (
            not isinstance(batch, list)
            or not 1 <= len(batch) <= MAX_PAGES
            or not all(isinstance(sku, str) for sku in batch)
            or len(set(batch)) != len(batch)
        ):
            raise ValueError("Invalid inspection batch")
        inspected.update(batch)
    if inspected != pages.keys() or not inspected <= seen:
        raise ValueError("Inspection records do not match the returned listings")
    if not any(page.get("digest") for page in pages.values()) or any(
        sku != page.get("id")
        or ("digest" in page and not valid_digest(page["digest"]))
        or ("digest" not in page and not page.get("issues"))
        for sku, page in pages.items()
    ):
        raise ValueError("Missing or mismatched product evidence")
    if admit(brief, run["selected"], pages, policy=run["policy"]) != run["admission"]:
        raise ValueError("Stored admission differs from the inspected listings")
    checks = admit(brief, pages, pages, policy=run["policy"])
    coverage = estimate(events, run["pages"], checks)
    if selected:
        coverage["withheld"] = selection.sample(events)
    if coverage != run["coverage"]:
        raise ValueError("Coverage does not follow from the recorded sample")

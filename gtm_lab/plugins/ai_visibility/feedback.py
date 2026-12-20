"""Reconcile reviewed answers against a catalogue without editing the observation."""

import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from . import uk_scan
from .collection import DOTS, Line
from .commerce.links import links
from .discovery import LIMIT, Board, Evidence, Finding, Page, canonical, overview, supported
from .identity import Variant, listings
from .pilots.pod_identity import match


def proposal(page, selector=""):
    """Only propose consistent, variant-scoped offers. A reviewer must accept them."""
    if not page or page.finding or not page.check or not page.check.digest:
        return None
    c = page.check
    offers = c.offers
    if (
        not offers
        or len(offers) > 2
        or (selector and not any(o.selector == selector for o in offers))
        or not uk_scan.permitted(page.url)
        or urlsplit(page.url).hostname != "grind.co.uk"
    ):
        return None
    if any(
        not o.selector
        or not o.sku
        or not o.pack
        or o.blend not in {"House decaf", "Dark decaf"}
        or not o.price
        or o.availability != "In stock"
        for o in offers
    ):
        return None
    if any(
        len({getattr(o, k) for o in offers}) != len(offers) for k in ("selector", "sku", "blend")
    ):
        return None
    first = offers[0]
    if (
        len({(o.pack, o.price) for o in offers}) != 1
        or f"{first.pack} pods in heading" not in c.signals
        or "Order control wording" not in c.signals
        or any(o.blend not in c.signals for o in offers)
    ):
        return None
    # A merchant SKU is not a cross-retailer identifier.
    return Evidence(
        kind="Brand",
        match="Named blend",
        pack=first.pack,
        price=first.price,
        availability="Order option",
        variants=[Variant(blend=o.blend, sku=o.sku) for o in offers],
        note="The pack heading and Grind product group agree. Each listed blend has a distinct SKU and variant link with a GBP offer marked in stock. Select the blend before ordering. Page-wide stock wording can refer to other variants. Delivery and equivalence to supermarket packs remain unverified.",
    )


def destination(m):
    if m.get("link"):
        return canonical(m["link"])
    urls = links(m["quote"])
    if len(urls) == 1:
        try:
            return canonical(urls[0])
        except ValueError:
            return None
    return None


def reconcile(study, entries, board):
    result = {"links": [], "current": {}}
    if not supported(study.data.brief):
        return result
    eligible = study.indexed(entries)
    inventory = listings(board)
    pages = {p.url: p for p in board.pages}
    known_variants = {i["variant_url"] for i in inventory if i["variant_url"]}
    grouped = {}
    for row in entries:
        if (
            not row.get("matches")
            or row["surface"] == DOTS
            or not (
                row["slot"] in eligible
                or (row["origin"] == "exploration" and row["revision"] == study.revision)
            )
        ):
            continue
        current = []
        for index, m in enumerate(row["matches"]):
            line = Line.model_validate({k: m[k] for k in Line.model_fields if k in m})
            now = match(line, inventory, brand=study.data.brief["brand"])
            current.append(now)
            url = destination(m)
            if not url or len(url) > 1000 or line.role == "Unclassified":
                continue
            # Never send unassigned source lists or competitor-only recommendations for a check.
            if urlsplit(url).hostname != "grind.co.uk" and not re.search(
                r"\bgrind\b", re.sub(r"https?://\S+", "", line.quote), re.IGNORECASE
            ):
                continue
            if url == "https://grind.co.uk/" or url in uk_scan.INDEXES:
                continue
            grouped.setdefault(url, []).append(
                {
                    "slot": row["slot"],
                    "index": index,
                    "surface": row["surface"],
                    "role": line.role,
                    "rank": line.rank,
                    "before": m["result"]["state"],
                    "after": now["state"],
                    "observed": row["observed_at"],
                    "catalogue": row.get("catalogue", ""),
                }
            )
        result["current"][row["slot"]] = current
    for url, uses in grouped.items():
        page_url, selector = uk_scan.response_product(url)
        if (exact := pages.get(url)) and exact.finding:
            page_url, selector = url, ""
        p = pages.get(page_url)
        draft = proposal(p, selector)
        stage = (
            "New destination"
            if not p
            else "Excluded"
            if p.finding and p.finding.match == "Different product"
            else "Reviewed"
            if p.finding and (not selector or url in known_variants)
            else "Ready for review"
            if draft
            else "Manual review"
        )
        u = urlsplit(url)
        label = (
            "Grind · " + u.path.split("/")[-1].replace("-", " ").capitalize()
            if u.hostname == "grind.co.uk"
            else u.hostname
        )
        result["links"].append(
            {
                "url": url,
                "page_url": page_url,
                "label": p.label if p else label[:140],
                "uses": uses,
                "stage": stage,
                "can_check": uk_scan.permitted(page_url),
                "proposal": draft.model_dump() if draft else None,
            }
        )
    return result


def workspace_board(study, entries, board):
    from .pilots.source_selection import QUESTION, reference

    return {
        **overview(board, study.data.brief),
        "feedback": reconcile(study, entries, board),
        "selection": QUESTION if reference(study, board) else None,
    }


def from_response(study, entries, action):
    board = study.board
    feedback = reconcile(study, entries, board)
    item = next((x for x in feedback["links"] if action.urls == [x["url"]]), None)
    if not item or action.revision != board.stamp:
        raise ValueError("Select one linked destination from a current reviewed answer.")
    url = item["page_url"]
    pages = {p.url: p for p in board.pages}
    page = pages.get(url)
    stamp = datetime.now(UTC).isoformat()
    if action.action == "check_response":
        if not page and len(pages) >= LIMIT:
            raise ValueError("The catalogue already contains 50 pages.")
        if not page:
            page = Page(url=url, label=item["label"], origin="AI response", discovered=stamp)
        elif not item["can_check"]:
            raise ValueError("Use the manual review form for this destination.")
        check = uk_scan.inspect(url)[0] if item["can_check"] else None
        slots = list(dict.fromkeys(x["slot"] for x in item["uses"]))
        if check is not None:
            page = page.with_check(check)
        pages[url] = page.model_copy(
            update={"response_slots": list(dict.fromkeys(page.response_slots + slots))}
        )
    elif action.action == "confirm_offer" and page and item["proposal"]:
        finding = Finding(**item["proposal"], checked=stamp, reviewer="Research")
        pages[url] = page.model_copy(update={"finding": finding})
    else:
        raise ValueError("Check the linked page and review the actual variant evidence first.")
    return Board(pages=list(pages.values()), indexes=board.indexes)

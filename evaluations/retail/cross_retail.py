"""Source-scoped discovery, eligibility checks and evidence strength for UK decaf pods."""

import re
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
from typing import Literal

from pydantic import Field

from gtm_lab.contracts import Name, Value
from gtm_lab.plugins.ai_visibility import uk_scan
from gtm_lab.plugins.ai_visibility.commerce.offer_terms import SUBSCRIPTION_REQUIRED, offer_copy
from gtm_lab.plugins.ai_visibility.identity import gtin_key, validate_gtin
from gtm_lab.plugins.ai_visibility.pilots.coffee import DECAF, decaf_conflict

from . import shelves, waitrose
from .offer_terms import (
    OTHER_EXCLUSION,
    original_compatible,
    original_denied,
    restrictions,
)


class PodBrief(Value):
    brand: Name
    product: Literal["Decaf Eco Pods", "Decaf coffee pods"]
    market: Literal["UK"]
    pack: int = Field(strict=True, gt=0, le=200)
    under_pence: int = Field(strict=True, gt=0, le=100000)
    preference: Literal["Home compostable when documented"]


ERRORS = (*waitrose.ERRORS, IndexError, RecursionError)
POLICY = "pods-v2"


def counts(text):
    text = text.casefold()
    sizes = set()

    def case(m):
        sizes.add(int(m[1]) * int(m[2]))
        return " "

    text = re.sub(r"\b(\d+)\s*[x×]\s*(\d+)\b", case, text)
    for pattern in [
        r"\b(\d+)\s+(?:(?:single dose|coffee|nespresso)\s+)?(?:capsules?|pods?|nespresso)\b",
        r"\bx\s*(\d+)\b",
        r"\b(\d{1,3})s\b",
        r"\b(?:box|pack|sleeve) of (\d+)\b",
        r"^(\d+) (?:espresso|coffee|decaf|original)\b",
    ]:
        sizes.update(map(int, re.findall(pattern, text)))
    return sorted(sizes)


def screen(brief, hit):
    name = OTHER_EXCLUSION.sub(" ", hit["name"].casefold())
    sizes = counts(name)
    return bool(
        re.search(DECAF, name)
        and brief.brand.casefold() not in name
        and not re.search(r"vertuo|dolce gusto|a modo mio|tassimo|sachets", name)
        and (not sizes or brief.pack in sizes)
    )


def verify(brief, hit, html):
    row = shelves.inspect(hit, html)
    description = " ".join(row.pop("text").split()).casefold()
    body = " ".join((row["name"] + " " + description).split()).casefold()
    reasons = row["issues"]
    offer = row.pop("offer", {})
    terms = offer_copy(offer)
    reasons.extend(restrictions(offer, body, terms, brief.pack, row["pence"]))
    row["packs"] = counts(body)
    row["evidence"] = [
        m[0]
        for m in re.finditer(
            r"\bnespresso[®*™\s-]+original(?:line)?\b(?: line| compatible| machines)?|home[ -]compostable|\b\d+ (?:single dose )?(?:capsules|pods)\b",
            body,
        )
    ][:5]
    row["original"] = original_compatible(body) and not original_denied(terms)
    row["home"] = bool(re.search(r"\bhome[ -]compostable\b", body)) and not re.search(
        r"\b(?:not|never|no)\b[^.]{0,25}home[ -]compostable|home[ -]compostable[^.]{0,15}\b(?:false|no|unconfirmed)\b",
        body,
    )
    if (
        decaf_conflict(row["name"].casefold(), description)
        or not re.search(r"\b(?:pods?|capsules?)\b", body)
        or re.search(r"\b(?:not decaf\w*|half[ -]caf\w*|refillable|cleaning)\b", body)
    ):
        reasons.append("Check decaf coffee pods")
    if not screen(brief, hit) or brief.brand.casefold() in row["brand"].casefold():
        reasons.append("Outside competitor screen")
    if row["packs"] != [brief.pack]:
        reasons.append("Missing or inconsistent pack count")
    if row["pence"] >= brief.under_pence:
        reasons.append("At or above price ceiling")
    if original_denied(body) or original_denied(terms):
        reasons.append("Original compatibility contradicted")
    elif not row["original"]:
        reasons.append("Original line unconfirmed")
    if SUBSCRIPTION_REQUIRED.search(body) or re.search(r"multipack|bundle|variety pack", body):
        reasons.append("Check one-off pack")
    try:
        codes = row.pop("codes")
        keys = (
            {gtin_key(validate_gtin(c)) for c in codes if c} if isinstance(codes, list) else set()
        )
    except (TypeError, ValueError):
        keys = set()
    row["gtin"] = next(iter(keys)) if len(keys) == 1 else ""
    return row


class Session(waitrose.Session):
    """Charge discovery once per seller. Product reads share one twelve-listing ledger."""

    def __init__(self, brief, reader=uk_scan._read_html):
        super().__init__(reader, reader)
        self.brief = brief

    def discover_retailers(self, retailers: list[Literal["waitrose", "maxi", "direct"]]) -> dict:
        """Search one or more UK retailers. Use each at most once. Returns plausible cards only."""
        batches = []
        for shop in dict.fromkeys(retailers):
            if shop not in shelves.ROUTES or any(s["shop"] == shop for s in self.searches):
                continue
            label, url = shelves.ROUTES[shop]
            event = {"shop": shop, "url": url, "cards": []}
            self.searches.append(event)
            try:
                html = self.search_reader(url)
                cards = shelves.cards(shop, html)
                if not cards or len({c["id"] for c in cards}) != len(cards):
                    raise ValueError("Ambiguous results")
                hits = {c["id"]: c for c in cards if screen(self.brief, c)}
                event.update(digest=sha256(html.encode()).hexdigest(), cards=cards)
                self.hits.update(hits)
                batches.append(
                    {
                        "retailer": label,
                        "seen": len(cards),
                        "candidates": [
                            {k: c[k] for k in ("id", "name", "price")} for c in hits.values()
                        ],
                    }
                )
            except ERRORS as exc:
                event["error"] = waitrose.failure(exc)
                batches.append({"retailer": label, "error": event["error"]})
        return {"batches": batches, "remaining_reads": waitrose.MAX_PAGES - len(self.pages)}

    def verify(self, hit, html):
        return verify(self.brief, hit, html)

    def _inspect(self, sku):
        try:
            return super()._inspect(sku)
        except ERRORS as exc:
            return {"id": sku, "url": self.hits[sku]["url"], "issues": [waitrose.failure(exc)]}


def admission(pages, selected):
    return {
        i: pages[i]["issues"]
        if i in pages and pages[i].get("digest")
        else pages.get(i, {}).get("issues") or ["No inspected listing"]
        for i in dict.fromkeys(selected)
    }


def estimate(brief, searches, pages, selected):
    """Measure sampling and corroboration separately. No extrapolation beyond the returned cards."""
    if len(pages) > waitrose.MAX_PAGES:
        raise ValueError("Unexposed listing")
    return project_offers(brief, searches, pages, selected)


def project_offers(brief, searches, pages, selected):
    """Combine seller evidence after the caller has enforced each wave's budget."""
    source = {s["shop"]: s for s in searches}
    if len(source) != len(searches) or set(source) - shelves.ROUTES.keys():
        raise ValueError("Unexpected source")
    queue = {}
    rows = []
    for shop, (label, url) in shelves.ROUTES.items():
        event = source.get(shop, {"error": "Not searched", "cards": [], "url": url})
        cards = event["cards"]
        if event["url"] != url or len(cards) > 40 or bool(cards) == bool(event.get("error")):
            raise ValueError("Invalid shelf")
        seen = set()
        for c in cards:
            key = c["id"]
            if key != shelves.listing_id(shop, c["url"]) or key in seen:
                raise ValueError("Invalid card")
            seen.add(key)
            if screen(brief, c):
                queue[key] = c
        rows.append(
            {
                "shop": shop,
                "label": label,
                "url": url,
                "error": event.get("error"),
                "seen": len(cards),
                "plausible": len(seen & queue.keys()),
            }
        )
    if pages.keys() - queue.keys():
        raise ValueError("Unexposed listing")
    groups = defaultdict(list)
    for key, page in pages.items():
        card = queue[key]
        if (
            key != page["id"]
            or card["url"] != page["url"]
            or (page.get("digest") and card["name"] != page["name"])
        ):
            raise ValueError("Evidence mismatch")
        if (
            page.get("digest")
            and not page["issues"]
            and (
                not re.fullmatch("[a-f0-9]{64}", page["digest"])
                or page["packs"] != [brief.pack]
                or page["stock"] != "InStock"
                or not page["original"]
                or not 0 < page["pence"] < brief.under_pence
            )
        ):
            raise ValueError("Unsupported admission")
        if page.get("gtin"):
            groups[validate_gtin(page["gtin"])].append(page)
    decisions = admission(pages, selected)
    results = []
    for key, card in queue.items():
        page = pages.get(key, {})
        read = bool(page.get("digest"))
        state = (
            "Uninspected"
            if not page
            else "Read failed"
            if not read
            else "Held"
            if page["issues"]
            else "Verified"
            if decisions.get(key) == []
            else "Not selected"
        )
        code = page.get("gtin", "")
        peers = groups.get(code, [])
        identity = "Single retailer" if code else "No unique barcode"
        if len(peers) > 1:
            # Require exact agreement before suggesting a link. No fuzzy transitive merges.
            if (
                len(
                    {
                        (p["brand"].casefold(), tuple(p["packs"]), p["name"].casefold())
                        for p in peers
                    }
                )
                != 1
            ):
                identity = "Review shared barcode"
            elif (
                len({p["id"].partition(":")[0] for p in peers if decisions.get(p["id"]) == []}) > 1
                and state == "Verified"
            ):
                identity = "Corroborated"
        results.append(
            {
                "id": key,
                "shop": key.split(":")[0],
                "url": card["url"],
                "name": card["name"],
                "state": state,
                "identity": identity if read else None,
                "gtin": code,
                "pence": page.get("pence"),
                "home": page.get("home"),
                "issues": page.get("issues", []),
            }
        )
    for row in rows:
        own = [r for r in results if r["shop"] == row["shop"]]
        row.update(
            inspected=sum(r["state"] not in ("Uninspected", "Read failed") for r in own),
            verified=sum(r["state"] == "Verified" for r in own),
        )
    accepted = [r for r in results if r["state"] == "Verified"]
    return {
        "sources": rows,
        "offers": results,
        "verified": len(accepted),
        "inspected": sum(r["inspected"] for r in rows),
        "plausible": len(results),
        "unavailable": sum(bool(r["error"]) for r in rows),
        "groups": len(
            {r["gtin"] if r["identity"] == "Corroborated" else r["id"] for r in accepted}
        ),
    }


def confidence(coverage, pages):
    """Stress the recorded sample by withdrawing each seller, without reallocating reads."""
    offers = coverage["offers"]
    verified = [o for o in offers if o["state"] == "Verified"]

    def group(o):
        return o["gtin"] if o["identity"] == "Corroborated" else o["id"]

    retained = {}
    for source in coverage["sources"]:
        remaining = {group(o) for o in verified if o["shop"] != source["shop"]}
        retained[source["shop"]] = len(remaining)
    # Brand overlap is a review lead only. It cannot grant a cross-shop product match.
    pairs = []

    def mentions(brand, name):
        return len(brand) >= 3 and re.search(
            r"(?<!\w)" + re.escape(brand) + r"(?!\w)", name, re.IGNORECASE
        )

    for left, right in combinations(offers, 2):
        if left["shop"] == right["shop"] or not left["identity"] or not right["identity"]:
            continue
        a, b = (pages[r["id"]] for r in (left, right))
        shared = a["gtin"] and a["gtin"] == b["gtin"]
        if not (shared or mentions(a["brand"], b["name"]) or mentions(b["brand"], a["name"])):
            continue
        if shared:
            label = (
                "Corroborated"
                if left["identity"] == right["identity"] == "Corroborated"
                else "Check shared barcode"
            )
        else:
            label = "Different barcodes" if a["gtin"] and b["gtin"] else "Identity unresolved"
        pairs.append({"left": a["id"], "right": b["id"], "reason": label})
    total = coverage["plausible"]
    return {
        "sample_checked": coverage["inspected"] / total if total else None,
        "unread": total - coverage["inspected"],
        "held": sum(o["state"] == "Held" for o in offers),
        "corroborated": len({group(o) for o in verified if o["identity"] == "Corroborated"}),
        "retained": retained,
        "minimum_retention": min(retained.values()) / coverage["groups"] if verified else None,
        "pairs": pairs,
    }

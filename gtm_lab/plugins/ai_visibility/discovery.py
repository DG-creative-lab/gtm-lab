"""Campaign-scoped digital coverage. A reference to an offer is not a second seller."""

import re
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, StrictBool, TypeAdapter, field_validator, model_validator

from gtm_lab.contracts import Name, Value

from .commerce.links import canonical
from .identity import Variant, gtin_key, inventory, validate_gtin
from .pilots.grind import PILOT, pilot_queries, supported
from .research_scope import PUBLIC

LIMIT = 50


class Evidence(Value):
    kind: Literal["Brand", "Retailer", "Comparison", "Editorial", "Community"]
    match: Literal["Exact variant", "Named blend", "Product family", "Different product"]
    pack: int | None = Field(default=None, ge=1, le=10000, strict=True)
    availability: Literal["Order option", "Sold out", "Listing only", "Unknown"] = "Unknown"
    price: str = Field(default="", pattern=r"^(?:£\d{1,5}\.\d{2})?$")
    note: str = Field(min_length=8, max_length=480)
    variants: list[Variant] = Field(default_factory=list, max_length=2, exclude_if=lambda v: not v)
    one_off: StrictBool | None = Field(default=None, exclude_if=lambda v: v is None)
    one_off_price: str = Field(
        default="", pattern=r"^(?:£\d{1,5}\.\d{2})?$", exclude_if=lambda v: not v
    )

    @model_validator(mode="after")
    def direct_only(self):
        if self.variants:
            if self.match == "Exact variant":
                raise ValueError("Record pilot variants with a blend or family match.")
            if self.kind not in ("Brand", "Retailer") or self.match == "Different product":
                raise ValueError("Only a reviewed seller can identify a matching pack.")
            blends = {v.blend for v in self.variants}
            if len(blends) != len(self.variants) or ("Unknown" in blends and len(blends) > 1):
                raise ValueError("Choose distinct named blends or a single unspecified blend.")
            if (self.match == "Named blend") != ("Unknown" not in blends):
                raise ValueError("The selected product match and blend must agree.")
            ids = [gtin_key(v.gtin) for v in self.variants if v.gtin]
            if len(ids) != len(set(ids)):
                raise ValueError("Different blends cannot share a barcode on this listing.")
        if (self.kind not in ("Brand", "Retailer") or self.match == "Different product") and (
            self.availability != "Unknown" or self.price or self.one_off is not None
        ):
            raise ValueError("Only a matching seller page can support an offer.")
        if self.one_off_price and self.one_off is not True:
            raise ValueError("Record a one-off price only if a one-off purchase is available.")
        return self


class Finding(Evidence):
    checked: str
    reviewer: Literal["Research", "Operator"] = "Research"


class OfferSignal(Value):
    blend: str
    sku: str
    selector: str = Field(default="", pattern=r"^\d{0,24}$", exclude_if=lambda v: not v)
    pack: int | None = Field(default=None, exclude_if=lambda v: v is None)
    price: str
    availability: str

    gtin: str = Field(default="", exclude_if=lambda v: not v)
    _barcode = field_validator("gtin")(validate_gtin)

    def describe(self):
        return " · ".join(x for x in (self.blend, self.sku, self.price, self.availability) if x)


class Check(Value):
    at: str
    status: str
    signals: list[str] = Field(default_factory=list)
    offers: list[OfferSignal] = Field(default_factory=list)
    digest: str = ""
    barcodes: list[str] = Field(default_factory=list, exclude_if=lambda v: not v)

    @field_validator("barcodes")
    @classmethod
    def valid_barcodes(cls, codes):
        return [validate_gtin(v) for v in codes if v]


class Page(Value):
    url: str = Field(max_length=1000)
    label: Name
    origin: Name
    finding: Finding | None = None
    check: Check | None = None
    via: str = ""
    search_query: str = ""
    discovered: str = ""
    response_slots: list[str] = Field(default_factory=list, exclude_if=lambda v: not v)

    last_successful_check: Check | None = Field(default=None, exclude_if=lambda v: v is None)

    _url = field_validator("url")(canonical)

    @property
    def successful_check(self):
        return self.check if self.check and self.check.digest else self.last_successful_check

    def with_check(self, check: Check):
        return self.model_copy(
            update={
                "check": check,
                "last_successful_check": None if check.digest else self.successful_check,
            }
        )


class Board(Value):
    pages: list[Page] = Field(default_factory=list, max_length=LIMIT)
    indexes: dict[str, Check] = Field(default_factory=dict)

    @property
    def stamp(self):
        return sha256(self.model_dump_json().encode()).hexdigest()


class Action(Value):
    revision: str
    action: Literal[
        "categories", "scan", "add", "review", "search", "check_response", "confirm_offer"
    ]
    category: (
        Literal[
            "Brand",
            "Retailers",
            "Reviews",
            "Communities",
            "Alternatives",
            "Specialists",
            "MaxiCoffee",
        ]
        | None
    ) = None
    urls: list[str] = Field(default_factory=list, max_length=LIMIT)
    evidence: Evidence | None = None

    @field_validator("urls")
    @classmethod
    def clean_urls(cls, items):
        if any(len(item) > 1000 for item in items):
            raise ValueError("URL too long.")
        return list(dict.fromkeys(canonical(item) for item in items))


def initial(brief):
    if not supported(brief):
        return Board()
    return Board(pages=TypeAdapter(list[Page]).validate_json(PILOT.read_bytes()))


def queries(brief):
    brand = brief["brand"]
    item = brief.get("item", "")
    market = brief.get("market", "")
    if supported(brief):
        return pilot_queries()
    if not all(brief.get(k) for k in PUBLIC):
        return {}
    target = f'"{brand}" {item} {market}'
    category = re.sub(
        r"(?<!\w)" + re.escape(brand) + r"(?!\w)", "", item, flags=re.IGNORECASE
    ).strip()
    return {
        "Brand": target + " official",
        **({"Alternatives": f"{category} {market} compare alternatives"} if category else {}),
        "Retailers": target + " buy price stock",
        "Reviews": target + " reviewed comparison",
        "Communities": target + " experience forum OR site:reddit.com",
    }


def update(board, action, brief, *, key=""):
    pages = {p.url: p for p in board.pages}
    if action.action == "categories":
        if not supported(brief) or len(pages) >= LIMIT:
            raise ValueError("Choose a supported UK project with room for more leads.")
        from .candidate_coverage import refresh

        return refresh(board)
    if action.action == "scan":
        if not supported(brief):
            raise ValueError("This source connector covers UK Grind decaf pods only.")
        from .uk_scan import scan

        return scan(board)
    if action.action == "search":
        if (
            not supported(brief)
            or not action.category
            or not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", key)
        ):
            raise ValueError("Choose a UK Grind search and provide your SerpApi key.")
        if len(pages) >= LIMIT:
            raise ValueError("This project already has 50 pages.")
        from .uk_scan import search_uk

        query = queries(brief)[action.category]
        for url in search_uk(query, key):
            if url not in pages and len(pages) < LIMIT:
                pages[url] = Page(
                    url=url,
                    label=urlsplit(url).hostname[:140],
                    origin="SerpApi · " + action.category,
                    search_query=query,
                    discovered=datetime.now(UTC).isoformat(),
                )
        if len(pages) == len(board.pages):
            raise ValueError("The search returned no new HTTPS links.")
    elif action.action == "add":
        for url in action.urls:
            if url not in pages:
                pages[url] = Page(url=url, label=urlsplit(url).hostname, origin="Imported link")
        if not action.urls or len(pages) == len(board.pages):
            raise ValueError("Add at least one new source URL.")
    elif action.action == "review":
        if len(action.urls) != 1 or action.urls[0] not in pages or not action.evidence:
            raise ValueError("Select an existing page and record the evidence.")
        if supported(brief) and action.evidence.match == "Exact variant":
            raise ValueError("Use blend and pack evidence for the pilot.")
        if not supported(brief) and (
            action.evidence.match == "Named blend" or action.evidence.variants
        ):
            raise ValueError("Review the exact campaign variant or select the product family.")
        page = pages[action.urls[0]]
        finding = Finding(
            **action.evidence.model_dump(),
            checked=datetime.now(UTC).isoformat(),
            reviewer="Operator",
        )
        pages[page.url] = page.model_copy(update={"finding": finding})
    else:
        raise ValueError("A reviewed response is required.")
    return Board(pages=list(pages.values()), indexes=board.indexes)


def caution(page, brief):
    f = page.finding
    if not f:
        return "Review the link before counting it."
    if f.match == "Different product":
        return ""
    if page.check and not page.check.digest:
        return "Check manually. The last request failed."
    if page.check and page.check.at > f.checked:
        flags = page.check.signals
        for offer in page.check.offers:
            if f.price and offer.price and offer.price != f.price:
                return "Price differs in product markup. Check the variant and purchase terms."
            if (f.availability == "Sold out" and offer.availability == "In stock") or (
                f.availability == "Order option" and offer.availability == "Out of stock"
            ):
                return "Availability differs in product markup. Confirm the selected variant."
        if f.kind in {"Brand", "Retailer"}:
            if "Sold-out wording" in flags and (
                "Order control wording" in flags or f.availability == "Order option"
            ):
                return "Conflicting order signals. Check the chosen variant."
            if "Order control wording" in flags and f.availability == "Sold out":
                return "Order wording changed. Recheck stock."
            if not flags:
                return "No clear product signals. Recheck this page."
    if f.kind in {"Brand", "Retailer"}:
        if not supported(brief) and f.match != "Exact variant":
            return "Confirm the exact variant and order target."
        if f.match == "Product family":
            return "Confirm the blend and pack identifier."
    return ""


def pack_scope(page, brief):
    if not supported(brief):
        return ""
    item = brief.get("item", "").casefold()
    desired = re.search(r"\b(ten|\d+)\s*[- ]\s*(?:pack|pods?|capsules?)\b", item)
    if not desired or not page.finding or page.finding.kind not in ("Brand", "Retailer"):
        return ""
    count = 10 if desired[1] == "ten" else int(desired[1])
    if page.finding.pack != count:
        return f"Context only. The brief asks for {count} pods."
    return ""


def overview(board, brief):
    return {
        **board.model_dump(),
        "scope_notes": {p.url: pack_scope(p, brief) for p in board.pages if pack_scope(p, brief)},
        "cautions": {p.url: warning for p in board.pages if (warning := caution(p, brief))},
        "revision": board.stamp,
        "supported": supported(brief),
        "identity": inventory(board) if supported(brief) else None,
        "queries": queries(brief),
    }


def research_report(board, brief):
    origins = {}
    for page in board.pages:
        origins[page.origin] = origins.get(page.origin, 0) + 1
    return {
        "title": "Digital coverage research",
        "answer": f"{len(board.pages)} candidate pages in this project. "
        + (
            "Open Digital coverage to run public page checks or add search results."
            if supported(brief)
            else "These are proposed queries. Use Campaign evidence to approve a web search and investigate an accepted answer."
        ),
        "queries": queries(brief),
        "origins": origins,
        "sources": [
            {
                "id": str(i),
                "url": p.url,
                "label": p.label,
                "claim": " · ".join(
                    filter(
                        None,
                        [p.origin, p.via, p.check.status if p.check else "", caution(p, brief)],
                    )
                ),
            }
            for i, p in enumerate(board.pages, 1)
        ],
    }


def verification_report(board, brief):
    sources = []
    sellers = []
    mentions = []
    uncertain = 0
    unavailable = []
    pilot = supported(brief)
    for page in board.pages:
        f = page.finding
        if f and f.match == "Different product":
            continue
        if not f:
            if page.check and page.check.offers:
                sources.append(
                    {
                        "id": str(len(sources) + 1),
                        "label": page.label,
                        "url": page.url,
                        "claim": f"Unreviewed product markup · {page.check.at[:10]} · "
                        + ", ".join(o.describe() for o in page.check.offers),
                    }
                )
            uncertain += 1
            continue
        date = f.checked[:10]
        unit = "pods" if pilot else "units"
        identity = f.match + (f" · {f.pack} {unit}" if f.pack else "")
        details = [date, f.kind, identity]
        if f.kind in {"Brand", "Retailer"}:
            details.extend([f.availability, f.price])
            in_scope = not pack_scope(page, brief) if pilot else f.match == "Exact variant"
            if f.availability == "Order option" and in_scope:
                sellers.append(page.label)
            if f.availability == "Sold out" and in_scope:
                unavailable.append(page.label)
        elif f.kind in {"Community", "Editorial"}:
            mentions.append(page.label)
        details.extend([f.note, caution(page, brief), pack_scope(page, brief)])
        if page.check:
            details.append(f"Automated check {page.check.at[:10]} · {page.check.status}.")
            if page.check.offers:
                details.append(
                    "Product markup only · " + ", ".join(o.describe() for o in page.check.offers)
                )
        sources.append(
            {
                "id": str(len(sources) + 1),
                "label": page.label,
                "url": page.url,
                "claim": " · ".join(d for d in details if d),
            }
        )
    lines = []
    if sellers:
        lines.append("Order options recorded on " + ", ".join(sellers) + ".")
    if unavailable:
        lines.append("Sold out at review · " + ", ".join(unavailable) + ".")
    if mentions:
        lines.append("Product discussion · " + ", ".join(mentions) + ".")
    if not any(p.finding and p.finding.match != "Different product" for p in board.pages):
        lines.append("No matching pages have been reviewed. Start with Digital coverage.")
    flagged = [p.label for p in board.pages if p.finding and caution(p, brief)]
    if flagged:
        lines.append("Recheck before comparing offers · " + ", ".join(flagged) + ".")
    if uncertain:
        lines.append(f"{uncertain} unreviewed links.")
    lines.append(
        "See the dates below. Current delivery, exact pack equivalence and assistant visibility remain unverified."
        if pilot
        else "These are dated observations. Distinguish recorded checkout terms from current stock, fulfilment and AI visibility."
    )
    return {"title": "Where the product appears", "answer": " ".join(lines), "sources": sources}

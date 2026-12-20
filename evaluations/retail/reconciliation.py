"""Reconcile a single UK decaf study. Listing and reference adapters own the facts."""

import re
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Literal

from pydantic import AwareDatetime, Field, field_validator

from gtm_lab.contracts import Key, Value
from gtm_lab.plugins.ai_visibility.identity import gtin_key, validate_gtin

from . import compatibility, shelves
from .public_product import host, product_link, uk_route
from .verification import GAP

Action = Literal["include", "ask", "hold", "conflict", "unavailable"]
WINDOW = timedelta(days=1)


class Listing(Value):
    key: Key
    url: str
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed: AwareDatetime | None
    name: str = Field(min_length=1)
    brand: str = Field(min_length=1)
    gtin: str
    packs: tuple[int, ...]
    original: bool = Field(strict=True)
    home: bool = Field(strict=True)
    pence: int | None = Field(strict=True, gt=0)
    stock: Literal["InStock", "OutOfStock", "Unknown"]
    issues: tuple[str, ...]

    @field_validator("gtin")
    @classmethod
    def normalise(cls, value):
        return gtin_key(validate_gtin(value))

    @field_validator("url")
    @classmethod
    def public_url(cls, value):
        return product_link(value)


class Reference(Value):
    key: Key
    target: Key
    observed: AwareDatetime
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source: str
    publisher: str
    gtin: str = ""
    support: Literal["confirmed", "conditional", "range", "held"]
    reason: str
    claim: str = ""


def listing(key, page, observed):
    """Adapt a verified-shop observation or a discovery product with a usable identifier."""
    if "id" in page:
        shop = page["id"].split(":")[0]
        if shelves.listing_id(shop, page["url"]) != page["id"]:
            raise ValueError("Unexpected seller URL")
        stock = page["stock"]
        home = page["home"]
    else:
        if not page["gtin"] or not uk_route(page["url"]):
            raise ValueError("Unbound public listing")
        # For the earlier reader an issue-free page had to pass the stock check.
        stock = (
            "OutOfStock"
            if "Offer marked out of stock" in page["issues"]
            else "Unknown"
            if page["issues"]
            else "InStock"
        )
        home = False
    return Listing(
        key=key,
        observed=observed,
        stock=stock,
        home=home,
        **{
            k: page[k]
            for k in (
                "name",
                "brand",
                "url",
                "digest",
                "gtin",
                "packs",
                "original",
                "pence",
                "issues",
            )
        },
    )


def check_route(ref, item):
    route = compatibility.ROUTES.get(item.gtin)
    if (
        not route
        or route.url != ref.source
        or route.publisher != ref.publisher
        or item.brand.casefold() != route.brand.casefold()
        or route.term not in item.name.casefold()
        or item.packs != (10,)
        or (ref.gtin and ref.gtin != item.gtin)
    ):
        raise ValueError("Reference does not belong to that product")
    if ref.support != "held" and (not ref.claim or not ref.gtin):
        raise ValueError("Missing variant evidence")
    if ref.support == "confirmed" and (
        route.kind != "brand" or route.unconditional_claim != ref.claim
    ):
        raise ValueError("No approved unconditional manufacturer statement")


def variant_terms(name, brand):
    """Extract product-specific terms while excluding pack and machine wording."""
    text = re.sub(r"\bfair[\s-]+trade\b", "fairtrade", name.casefold())
    text = re.sub(
        r"\b(?:for|fits?|compatible with)\s+(?:use with\s+)?"
        r"(?:nespresso[®*™\s-]+)?original(?:line)?"
        r"(?:\s+espresso)?(?:\s+machines?)?\b",
        " ",
        text,
    )
    text = re.sub(r"\bnespresso[®*™\s-]+original(?:line)?(?:\s+compatible)?\b", " ", text)
    words = set(re.findall(r"[^\W\d_]+", text, re.UNICODE))
    brand_words = set(re.findall(r"[^\W\d_]+", brand.casefold(), re.UNICODE))
    generic = {
        "a",
        "and",
        "aluminium",
        "box",
        "boxes",
        "capsule",
        "capsules",
        "coffee",
        "compatible",
        "count",
        "decaf",
        "decaffeinated",
        "decaffeinato",
        "fairtrade",
        "for",
        "machine",
        "machines",
        "nespresso",
        "of",
        "original",
        "pack",
        "pcs",
        "pod",
        "pods",
        "recyclable",
        "roast",
        "s",
        "sleeve",
        "the",
        "with",
        "x",
    }
    return words - brand_words - generic


def transferable(ref, item):
    """Require the listing to support the registered variant before using guidance."""
    try:
        check_route(ref, item)
    except ValueError:
        return False
    if ref.support != "confirmed":
        return True
    route = compatibility.ROUTES[item.gtin]
    return variant_terms(item.name, item.brand) == variant_terms(route.term, item.brand)


def current(observed, at):
    return observed is not None and timedelta(0) <= at - observed <= WINDOW


class Evidence:
    """One immutable set of observations per study. No arbitrary URLs or model-supplied claims."""

    def __init__(self, listings: list[Listing], references: list[Reference], at: datetime):
        if at.tzinfo is None:
            raise ValueError("Use a timezone-aware study date")
        self.at = at
        self.listings = MappingProxyType({p.key: p for p in listings})
        self.references = MappingProxyType({r.key: r for r in references})
        rows = [*listings, *references]
        if len(set(self.listings) | set(self.references)) != len(rows):
            raise ValueError("Repeated evidence handle")
        if len({p.url for p in listings} | {r.source for r in references}) != len(rows):
            raise ValueError("Supply one observation per source URL")
        for ref in references:
            if ref.target not in self.listings:
                raise ValueError("Unknown listing")
            check_route(ref, self.listings[ref.target])

    def reconcile(self, key):
        item = self.listings[key]
        shared = [
            p for p in self.listings.values() if p.key != key and item.gtin and p.gtin == item.gtin
        ]
        peers = []
        issues = list(item.issues)
        conflict = "Price conflict" in issues
        exact = item.packs == (10,)
        for other in shared:
            if not item.packs or not other.packs:
                continue
            if (
                other.packs != item.packs
                or other.brand.casefold() != item.brand.casefold()
                or variant_terms(item.name, item.brand) != variant_terms(other.name, other.brand)
            ):
                issues.append("Check conflicting brand, variant or pack for this barcode")
                conflict = True
            elif exact and other.digest != item.digest and host(other.url) != host(item.url):
                peers.append(other.key)
        # A reference without a bound barcode stays attached to its original check.
        refs = [
            r
            for r in self.references.values()
            if (r.target == key and transferable(r, item))
            or (
                r.target in peers
                and r.gtin == item.gtin
                and r.support != "held"
                and transferable(r, item)
            )
        ]
        valid = [r for r in refs if current(r.observed, self.at)]
        approved = [r.key for r in valid if r.support == "confirmed"]
        restrictions = [r.key for r in valid if r.support == "conditional"]
        original = [key] if item.original else []
        if exact:
            original += approved
        if len(valid) != len(refs) and not original:
            issues.append("Refresh secondary guidance")
        if restrictions:
            issues.append("Check the shopper’s machine and any exceptions")
        if original:
            issues = [i for i in issues if i not in (GAP, "Check Original compatibility")]
        elif (
            not restrictions and GAP not in issues and "Check Original compatibility" not in issues
        ):
            issues.append(GAP)
        if not exact:
            issues.append("Verify a single ten-pack")
        fresh = current(item.observed, self.at)
        if not fresh:
            issues.append("Refresh undated or expired seller evidence")
        if item.pence is None or item.pence >= 600:
            issues.append("Require a price under £6")
        if item.stock == "Unknown":
            issues.append("Check stock at this seller")
        if item.stock == "OutOfStock":
            issues.append("Offer marked out of stock")
        if conflict:
            action = "conflict"
        elif item.stock == "OutOfStock":
            action = "unavailable"
        elif restrictions and not any(
            i
            not in (
                GAP,
                "Check Original compatibility",
                "Check the shopper’s machine and any exceptions",
            )
            for i in issues
        ):
            action = "ask"
        elif issues:
            action = "hold"
        else:
            action = "include"
        return {
            "id": key,
            "action": action,
            "price": item.pence if "Price conflict" not in issues else None,
            "home": item.home,
            "machine": "conditional" if restrictions else "supported" if original else "unknown",
            "machineSources": sorted(restrictions or original),
            "peers": sorted(peers),
            "references": sorted(r.key for r in refs),
            "issues": list(dict.fromkeys(issues)),
            "fresh": fresh,
        }

    def decisions(self):
        return [self.reconcile(k) for k in sorted(self.listings)]

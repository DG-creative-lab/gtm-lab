"""Evidence from a single direct merchant read, with conservative offer attribution."""

import re
from datetime import UTC, datetime
from hashlib import sha256
from html import unescape
from http.client import HTTPException
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from . import generation
from .commerce import offer_terms
from .commerce.links import canonical, product_link
from .commerce.product_schema import Document, nodes, objects

MONEY = r"(?:[£€$]|GBP|EUR|USD)\s*\d+(?:[.,]\d+)?"
MEMBERS = r"(?:[\w-]+\s+){0,3}(?:members|subscribers)\b(?!\s+and\s+non[- ]members\b)"
RESTRICTED_PRICE = re.compile(
    rf"{MONEY}\s+(?:only\s+)?for\s+{MEMBERS}|"
    rf"\b(?:price|offer)\s+(?:is\s+)?(?:for|exclusive to)\s+{MEMBERS}|"
    r"\b(?<!non-)(?:member|subscriber|subscription)\s+(?:price|rate)\b|"
    r"\b(?<!non-)(?:members?|subscribers?)[ -]only\s+(?:price|offer)\b|"
    rf"^\s*{MEMBERS}\s+only\b",
    re.IGNORECASE,
)
MINIMUM_ORDER = re.compile(
    rf"(?<!no )\bmin(?:imum)?\.?\s+(?:order|basket|spend|purchase|cart)"
    rf"(?:\s+(?:value|amount|total))?\s*(?:of\s+|[:=]\s*)?{MONEY}"
    r"(?!\d|[.,]\d|\s+(?:is\s+)?(?:for|to get)\s+free[- ](?:shipping|delivery|postage))",
    re.IGNORECASE,
)


def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]{1,350}>", " ", str(value or ""))).split())


def matches(url, value):
    try:
        candidate = canonical(urljoin(url, value))
        return candidate.rstrip("/") == url.rstrip("/")
    except (TypeError, ValueError):
        return False


def product_data(doc, url):
    # One explicit product identity only. A group can have differently priced variants.
    if any(not matches(url, link) for link in doc.relations["canonical"]):
        return None
    products = [n for n in nodes(doc.schemas) if n.get("@type") in ("Product", "ProductGroup")]
    exact = [n for n in products if n.get("url") and matches(url, n["url"])]
    if len(exact) == 1:
        return exact[0]
    if len(products) == 1 and not products[0].get("url") and doc.relations["canonical"]:
        return products[0]
    return None


def unrestricted(terms, now, *, zone):
    text = offer_terms.offer_copy(terms)
    return (
        not terms.get("_conflict")
        and offer_terms.public_price(terms, now, zone=zone)
        and (
            "eligibleQuantity" not in terms or offer_terms.allows_one_box(terms["eligibleQuantity"])
        )
        and not {
            "eligibleCustomerType",
            "eligibleTransactionVolume",
            "eligibleRegion",
            "ineligibleRegion",
        }.intersection(terms)
        and not offer_terms.SUBSCRIPTION_REQUIRED.search(text)
        and not RESTRICTED_PRICE.search(text)
        and not MINIMUM_ORDER.search(text)
    )


def matches_offer_url(url, value):
    if matches(url, value):
        return True
    try:
        linked = canonical(urljoin(url, value))
    except (TypeError, ValueError):
        return False
    # A base page may advertise its only variant. A selected variant must match exactly.
    return (
        not urlsplit(url).query
        and linked.split("?")[0] == url
        and bool(re.fullmatch(r"variant=\d+", urlsplit(linked).query))
    )


def selected_offer(product, url):
    variant_url = None
    if product.get("@type") == "ProductGroup":
        variants = objects(product.get("hasVariant"))
        if len(variants) != 1:
            return None
        product = variants[0]
        variant_url = product.get("url")
    offers = objects(product.get("offers"))
    if len(offers) != 1 or offers[0].get("@type") != "Offer":
        return None
    offer = offers[0]
    identities = (
        variant_url,
        offer.get("url"),
        *(item.get("url") for item in objects(offer.get("itemOffered"))),
    )
    for identity in filter(None, identities):
        if not matches_offer_url(url, identity):
            return None
        url = canonical(urljoin(url, identity))
    return offer


def offer_data(offer, *, zone):
    price = str(offer.get("price", ""))
    currency = str(offer.get("priceCurrency", ""))
    if not re.fullmatch(r"\d{1,7}(?:\.\d{1,4})?", price) or not re.fullmatch("[A-Z]{3}", currency):
        return None
    now = datetime.now(UTC)
    if not unrestricted(offer, now, zone=zone) or any(
        not isinstance(spec, dict)
        or (spec.get("@id") and len(spec) == 1)
        or not unrestricted(spec, now, zone=zone)
        for spec in offer_terms.entries(offer.get("priceSpecification", []))
    ):
        return None
    availability = str(offer.get("availability", "")).rsplit("/", 1)[-1]
    if availability not in {
        "InStock",
        "OutOfStock",
        "SoldOut",
        "PreOrder",
        "BackOrder",
        "LimitedAvailability",
    }:
        availability = "Unknown"
    return {"currency": currency, "price": price, "availability": availability}


def extract(url, html):
    doc = Document()
    doc.feed(html)
    doc.close()
    product = product_data(doc, url) or {}
    title = clean(product.get("name") or " ".join(doc.headings))[:180]
    if not title or re.search(
        r"access denied|verify you are|captcha|just a moment|not found|error 40\d",
        title,
        re.IGNORECASE,
    ):
        raise ValueError("No product title")
    identified_offer = selected_offer(product, url)
    host = urlsplit(url).hostname or ""
    zone = ZoneInfo("Europe/London") if host.endswith(".uk") else None
    offer = offer_data(identified_offer, zone=zone) if identified_offer else None
    parts = [title]
    if offer:
        parts.append(" ".join(offer.values()))
    if identified_offer:
        terms = " ".join(
            clean(identified_offer.get(key)) for key in ("name", "description")
        ).strip()
        if terms:
            parts.append("Offer terms · " + terms[:600])
    brand = product.get("brand")
    if isinstance(brand, dict):
        parts.append(clean(brand.get("name"))[:100])
    parts.append(clean(product.get("description"))[:750])
    # Preserve price qualifiers and specification labels from the rendered text.
    text = clean(" ".join(doc.text))
    anchor = text.lower().find(title.lower()[:30], len(title))
    if anchor >= 0:
        text = text[anchor:]
    parts.append(text[:850])
    for match in re.finditer(
        r"\b(?:weight|dimensions?|capacity|compatib\w*|materials?|specifications?|in stock|out of stock)\b|\d\s*(?:g|kg|ml|litres?|oz|mm|cm)\b|[£€$]\s*\d",
        text,
        re.IGNORECASE,
    ):
        start = match.start()
        if start > 800 and sum(map(len, parts)) < 2900:
            fragment = text[max(0, start - 48) : start + 95]
            if fragment not in " ".join(parts):
                parts.append(fragment)
    excerpt = clean(" ".join(parts))[:3000]
    # Discard private contact details from merchant footers.
    excerpt = re.sub(r"[\w.+-]+@[\w.-]+\.\w+", "[redacted]", excerpt)
    if generation.sensitive(excerpt) or generation.sensitive(title):
        raise ValueError("Sensitive page")
    return {
        "status": "read",
        "title": title,
        "excerpt": excerpt,
        "offer": offer,
        "digest": sha256(html.encode()).hexdigest(),
    }


def candidates(urls, original, limit, seen):
    rows = []
    for index, raw in enumerate(urls[:5], 1):
        try:
            url = product_link(raw)
        except (ValueError, TypeError):
            continue
        if url in seen or generation.sensitive(url):
            continue
        seen.add(url)
        rows.append(
            {"id": ("S" if original else "F") + str(index), "url": url, "original": original}
        )
        if len(rows) == limit:
            break
    return rows


def read(row, fetch):
    now = datetime.now(UTC).isoformat()
    try:
        data = extract(row["url"], fetch(row["url"]))
    except (
        HTTPException,
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        RecursionError,
        OverflowError,
        AssertionError,
    ):
        data = {"status": "unresolved"}
    return {**row, "time": now, **data}

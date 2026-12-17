"""Shared one-box purchase conditions for retailer and alternative offers."""

import re
from decimal import Decimal
from html import unescape

from ..collection import SUBSCRIPTION_REQUIRED
from ..merchant_pages import pack_evidence

UK_REGIONS = {
    "gb",
    "gbr",
    "uk",
    "united kingdom",
    "great britain",
    "england",
    "scotland",
    "wales",
    "northern ireland",
}
ALL_REGIONS = {"worldwide", "global", "all countries"}
LIMITED_DESTINATIONS = re.compile(
    r"\b(?:ships?|shipping|delivers?|delivery)\s+(?:to|in|within)\s+([a-z &,-]{2,70}?)\s+only\b|"
    r"\b(?:only (?:ships?|delivers?)|(?:ships?|delivers?) only)"
    r"\s+(?:to|in|within)\s+([a-z &,-]{2,70})(?=$|[.;!])"
)


def pack_text(text):
    text = re.sub(r"\b(\d+)\s*(?:pcs|pk)\b", r"\1 pods", text)
    return re.sub(r"\bpacks(?=\s+of\b)", "boxes", text)


def allows_one_box(quantity):
    bounds = (
        {k: quantity[k] for k in ("minValue", "maxValue", "value") if k in quantity}
        if isinstance(quantity, dict) and not quantity.get("_conflict")
        else {"value": quantity}
    )
    try:
        amounts = {k: Decimal(str(v)) for k, v in bounds.items()}
    except ArithmeticError:
        return False
    return (
        bool(amounts)
        and all(v.is_finite() for v in amounts.values())
        and amounts.get("minValue", 1) <= 1 <= amounts.get("maxValue", 1)
        and amounts.get("value", 1) == 1
    )


def regions(value):
    names = set()
    for entry in value if isinstance(value, list) else [value]:
        if isinstance(entry, dict):
            entry = entry.get("addressCountry") or entry.get("name") or entry.get("identifier")
        if isinstance(entry, dict):
            entry = entry.get("name") or entry.get("identifier")
        if isinstance(entry, str):
            for part in re.split(r"\s+(?:and|or)\s+|[,&/]", entry.casefold()):
                name = " ".join(part.replace(".", "").split()).removeprefix("the ")
                names.add("gb" if re.fullmatch(r"gb-[a-z]{3}", name) else name)
    return names


def allows_uk(offer, text):
    recognised = UK_REGIONS | ALL_REGIONS
    if "eligibleRegion" in offer and not regions(offer["eligibleRegion"]) & recognised:
        return False
    if regions(offer.get("ineligibleRegion")) & recognised:
        return False
    return all(
        regions(first or second) & recognised
        for first, second in LIMITED_DESTINATIONS.findall(text)
    )


def restrictions(offer, text, pack, *, uk=True):
    issues = []
    offer_text = " ".join(
        unescape(re.sub(r"<[^>]*>", " ", str(offer.get(key) or "")[:2000])).casefold()
        for key in ("name", "description")
    )
    offer_text = " ".join(offer_text.split())
    offer_packs, offer_bundle = pack_evidence(pack_text(offer_text))
    if offer_bundle or offer_packs - {pack}:
        issues.append("Check single ten-pack" if pack == 10 else "Check single pack")
    if "eligibleQuantity" in offer and not allows_one_box(offer["eligibleQuantity"]):
        issues.append("Check one-box offer quantity")
    if SUBSCRIPTION_REQUIRED.search(offer_text):
        issues.append("Subscription-only offer")
    if not uk or not allows_uk(offer, text + ". " + offer_text):
        issues.append("Check UK market")
    return issues

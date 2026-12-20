"""Rules for reviewed UK pod catalogues. Never use these to match an arbitrary web product."""

import re
from decimal import Decimal

from ..commerce.links import canonical, links, offer_destinations
from ..commerce.offer_terms import SUBSCRIPTION_REQUIRED
from ..identity import gtin_key, validate_gtin
from .grind_tasks import GBP_AMOUNT, ONE_OFF, budget_limit

EXCERPT = re.compile(
    r"\b(?:grind|decaf|pods?|capsules?|nespresso|vertuo|recommend|pick|avoid|sponsored)\b|https://|^\d+[.)]\s|\b\d{12,14}\b",
    re.IGNORECASE,
)


def match(line, items, *, brand="Grind"):
    """Compare one quoted item at a time. A URL elsewhere in the answer is not its seller."""
    text = line.quote.casefold()
    urls = links(line.quote) + ([line.link] if line.link else [])
    clean = set()
    for url in urls:
        try:
            clean.add(canonical(url).rstrip("/"))
        except ValueError:
            continue
    direct = [r for r in items if clean & offer_destinations(r)]
    text = re.sub(r"https?://\S+", "", text)
    gtins = set()
    invalid_code = False
    for digits in re.findall(r"(?<!\d)(?:\d{8}|\d{12,14})(?!\d)", text):
        try:
            gtins.add(gtin_key(validate_gtin(digits)))
        except ValueError:
            invalid_code = True
    named = bool(re.search(r"(?<!\w)" + re.escape(brand.casefold()) + r"(?!\w)", text))
    codes = [r for r in items if r["gtin"] and gtin_key(r["gtin"]) in gtins]
    blends = {
        b
        for b in ("House decaf", "Dark decaf")
        if re.search(r"\b" + b.split()[0].lower() + r"\b", text)
    }
    packs = {
        int(a or b)
        for a, b in re.findall(
            r"\b(\d{1,3})[ -]*(?:x\s*)?(?:pack|pods?|capsules?)\b|\bpack of (\d{1,3})\b", text
        )
    }
    if re.search(r"\bten[ -](?:pack|pods?)\b", text):
        packs.add(10)
    seller = [
        r
        for r in items
        if r["kind"] == "Retailer"
        and re.search(r"(?<!\w)" + re.escape(r["label"].casefold()) + r"(?!\w)", text)
    ]

    def outcome(state, reason, rows=()):
        return {
            "state": state,
            "reason": reason,
            "candidates": [
                {
                    k: r[k]
                    for k in (
                        "base_url",
                        "id",
                        "label",
                        "blend",
                        "pack",
                        "url",
                        "product_id",
                        "sku",
                        "variant_url",
                        "availability",
                        "price",
                        "one_off",
                        "one_off_price",
                    )
                    if k in r
                    and (k != "one_off" or r[k] is not None)
                    and (k != "one_off_price" or r[k])
                }
                for r in rows[:6]
            ],
        }

    if not named and not direct and not codes:
        return outcome("Outside catalogue", "No target product identifier in this excerpt.")
    if invalid_code:
        return outcome("Conflict", "Check the barcode before identifying this product.")
    if len(seller) > 1 or len(blends) > 1 or len(packs) > 1 or len(gtins) > 1 or len(clean) > 1:
        return outcome(
            "Ambiguous", "Split multiple products, links or pack sizes into separate excerpts."
        )
    if re.search(r"\b(?:beans?|ground coffee|instant coffee|caffeinated|regular coffee)\b", text):
        return outcome("Conflict", "Coffee format or caffeine status needs checking.")
    if (
        not direct
        and not codes
        and not re.search(r"\b(?:decaf|decaffeinated|pods?|capsules?)\b", text)
    ):
        return outcome("Brand only", "The brand alone does not identify a product.")
    # A linked alternative on a multi-blend brand page can omit the brand name.
    linked_alternative = (
        (
            line.role == "Mention"
            or (
                line.role == "Recommended"
                and len(direct) == 1
                and direct[0].get("variant_url") in clean
                and re.fullmatch(r"\d+ pod box \((?:house|dark) decaf\)", text.strip())
            )
        )
        and any(r["kind"] == "Brand" for r in direct)
        and re.search(r"\b(?:dark|house) (?:blend )?decaf\b", text)
    )
    if direct and not named and not gtins and not linked_alternative:
        return outcome(
            "Listing only",
            "The link points to a known page. Check which product the excerpt describes.",
            direct,
        )
    if gtins and not codes:
        return outcome("Conflict", "The barcode is absent from the reviewed catalogue.")
    if codes and clean and not direct:
        return outcome("Conflict", "Verify the declared barcode against the linked seller.")
    pool = direct or codes or seller or items
    if direct and seller and not any(r in seller for r in direct):
        return outcome("Conflict", "The named seller and destination disagree.")
    pool = [
        r
        for r in pool
        if (not codes or r in codes)
        and (not seller or r in seller)
        and (not blends or r["blend"] == "Unknown" or r["blend"] in blends)
        and (not packs or not r["pack"] or r["pack"] in packs)
    ]
    if not pool or any(r["conflict"] for r in pool):
        return outcome("Conflict", "The stated attributes conflict with the reviewed listings.")
    if codes and len({r["product_id"] for r in pool}) == 1 and pool[0]["product_id"]:
        return outcome(
            "Barcode match", "Reviewed GTIN matches. Confirm the seller separately.", pool
        )
    if direct and len(pool) == 1:
        r = pool[0]
        if r["blend"] == "Unknown" or not r["pack"]:
            return outcome(
                "Listing only", "The destination is known. Blend or count remains unresolved.", pool
            )
        return outcome(
            "Listing match",
            (
                "Blend available on the linked page. The link does not select a variant."
                if len(direct) > 1
                else "Direct product link and compatible attributes. Check fit and availability."
            ),
            pool,
        )
    if not blends and not packs and not seller:
        return outcome("Family only", "No unique blend, pack or seller.", pool)
    return outcome(
        "Candidate", "Text narrows the shortlist. Verify a product link or barcode.", pool
    )


def eligible(line, brief, task, source):
    """Require one reviewed offer supporting the exact recommendation and brief."""
    if line["result"]["state"] not in {"Barcode match", "Listing match"}:
        return False
    item = brief["item"].casefold()
    ten = bool(re.search(r"\b(?:ten|10)[ -](?:pack|pods?)", item))
    text = line["quote"].casefold()
    if re.search(r"\b(?:out of stock|sold out|unavailable)\b", text):
        return False
    one_off_required = ONE_OFF.search(item) or ONE_OFF.search(task["prompt"])
    if one_off_required and (
        line.get("purchase_terms") != "One-off" or SUBSCRIPTION_REQUIRED.search(text)
    ):
        return False
    budget = budget_limit(item, task["prompt"])
    if budget is not None and any(
        Decimal(value.replace(",", "")) >= budget for value in GBP_AMOUNT.findall(text)
    ):
        return False
    source_url = canonical(str(source)).rstrip("/")
    for offer in line["result"]["candidates"]:
        if source_url not in offer_destinations(offer):
            continue
        if offer["availability"] != "Order option" or (ten and offer["pack"] != 10):
            continue
        if one_off_required and offer.get("one_off") is not True:
            continue
        price = offer.get("one_off_price") if one_off_required else offer["price"]
        if budget is not None and (not price or Decimal(price[1:]) >= budget):
            continue
        return True
    return False

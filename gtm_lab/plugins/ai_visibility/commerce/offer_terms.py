"""Single-unit purchase checks. Currency and regional policies belong to the caller."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from html import unescape

SUBSCRIPTION_REQUIRED = re.compile(
    r"\b(?:subscription[- ]only|only (?:with|on|via|through|by) (?:an? |the )?subscription|"
    r"only available (?:as|on|with) (?:an? |the )?subscription|"
    r"(?:only|exclusively) (?:available )?(?:to|for) subscribers|"
    r"(?<!no )subscription (?:is )?required|"
    r"(?<!not )(?<!never )(?<!n't )requires? (?:an? )?subscription|must subscribe)\b",
    re.IGNORECASE,
)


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


def entries(value):
    return value if isinstance(value, list) else [value]


def offer_copy(offer):
    offer_text = " ".join(
        unescape(re.sub(r"<[^>]*>", " ", str(offer.get(key) or "")[:2000])).casefold()
        for key in ("name", "description")
    )
    return " ".join(offer_text.split())


def current_offer(offer, now, *, zone=UTC):
    # Date-only bounds include the whole supplied calendar day. Timestamped
    # bounds retain their offset, defaulting to UTC when no local zone was supplied.
    for field in (
        "validFrom",
        "availabilityStarts",
        "validThrough",
        "availabilityEnds",
        "priceValidUntil",
    ):
        if field not in offer:
            continue
        raw = offer[field]
        try:
            bound = datetime.fromisoformat(raw)
        except (TypeError, ValueError):
            return False
        if len(raw) == 10:
            current, bound = now.astimezone(zone).date(), bound.date()
        else:
            current = now
            if bound.tzinfo is None:
                bound = bound.replace(tzinfo=zone)
        if field in {"validFrom", "availabilityStarts"}:
            if current < bound:
                return False
        elif current > bound:
            return False
    return True


def pack_rate(spec):
    if "billingDuration" in spec or "billingIncrement" in spec:
        return False
    quantity = spec.get("referenceQuantity", {})
    if not isinstance(quantity, dict) or quantity.get("_conflict"):
        return False
    if "referenceQuantity" in spec and not allows_one_box(quantity):
        return False
    for terms in (spec, quantity):
        for key in ("unitCode", "unitText"):
            if key in terms and str(terms[key]).lower().strip() not in {
                "c62",
                "ea",
                "h87",
                "xpk",
                "xbx",
                "one",
                "each",
                "piece",
                "unit",
                "pack",
                "box",
                "sleeve",
            }:
                return False
    return True


def public_price(spec, now, *, zone=UTC):
    return (
        "validForMemberTier" not in spec and pack_rate(spec) and current_offer(spec, now, zone=zone)
    )

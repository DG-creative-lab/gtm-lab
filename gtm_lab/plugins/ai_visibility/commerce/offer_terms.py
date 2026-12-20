"""Single-unit purchase checks. Currency and regional policies belong to the caller."""

import re
from datetime import datetime, timedelta, timezone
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


def current_offer(offer, now, *, zone=None):
    # A date includes the whole merchant calendar day. With no known zone,
    # require an offset-free bound to hold at both ends of the civil time range.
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
        starts = field in {"validFrom", "availabilityStarts"}
        if bound.tzinfo is None:
            local_zone = zone or timezone(timedelta(hours=-12 if starts else 14))
            if len(raw) == 10:
                current, bound = now.astimezone(local_zone).date(), bound.date()
            else:
                current, bound = now, bound.replace(tzinfo=local_zone)
        else:
            current = now
        if (starts and current < bound) or (not starts and current > bound):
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


def public_price(spec, now, *, zone=None):
    return (
        "validForMemberTier" not in spec and pack_rate(spec) and current_offer(spec, now, zone=zone)
    )

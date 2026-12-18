"""Shared one-box purchase conditions for retailer and alternative offers."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from html import unescape
from zoneinfo import ZoneInfo

from ..collection import SUBSCRIPTION_REQUIRED
from ..merchant_pages import pack_evidence

DECAF = r"\b(?:decaf\w*|deca|dek)\b"
DECAF_EXCLUSION = re.compile(rf"\b(?:non[\s‐‑–-]+|not\s+(?:actually\s+)?){DECAF}")

CAFFEINE_EXCLUSION = re.compile(
    r"\b(?:non[\s‐‑–-]+|(?:no|not|never|without|doesn['’]t|don['’]t|isn['’]t|aren['’]t) "
    r"(?:actually )?(?:(?:contain|use|made (?:from|with)|include|using|containing) )?"
    r"(?:any )?(?:(?:regular|fully) )?)caffeinated\b"
)
CAFFEINATED_CLAIM = re.compile(
    r"\b(?:contains?|uses?|made (?:from|with)|(?:is|are))\s+(?:(?:regular|fully)\s+)?caffeinated\b|"
    r"(?:^|[.;]\s*)(?:(?:regular|fully)\s+)?caffeinated(?:\s+coffee)?(?:\s+(?:capsules?|pods?))?(?=\s*(?:[.;]|$))"
)


def decaf_conflict(name, description):
    return (
        DECAF_EXCLUSION.search(name + " " + description)
        or re.search(r"\bcaffeinated\b", CAFFEINE_EXCLUSION.sub(" ", name))
        or CAFFEINATED_CLAIM.search(CAFFEINE_EXCLUSION.sub(" ", description))
    )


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


UK = r"(?:the )?(?:u\.?k\.?|gb|gbr|united kingdom|great britain|england|scotland|wales|northern ireland)\b"
DELIVERY = r"(?:ship(?:s|ped|ping)?|deliver(?:s|y|ed|ing)?|dispatch(?:es|ed)?)"
BLOCKED = (
    r"(?:unavailable|excluded|prohibited|not (?:available|offered|possible|supported|allowed))"
)
# A limit on a promotion or a fee says nothing about whether the item ships.
PROMOTION_SCOPE = (
    r"(?! (?:from|under|in|for|as part of) (?:(?:our|this|the|a) )?free[ -](?:shipping|delivery|postage)\b"
    r"| from (?:(?:our|this|the|a) )?(?:promotions?|discounts?)\b)"
)
UK_EXCLUDED = re.compile(
    rf"\b(?:no|not|never|cannot|(?:do|does|ca|wo)n['’]t) (?:currently )?{DELIVERY} (?:to|in|within) {UK}"
    rf"|\bno {UK} {DELIVERY}\b(?! (?:fees?|costs?|charges?|surcharges?|restrictions?|limits?)\b)"
    rf"|\b(?:{UK} {DELIVERY}|{DELIVERY} (?:to|in|within) {UK}) (?:is )?{BLOCKED}\b{PROMOTION_SCOPE}"
    rf"|\b{DELIVERY} (?:is )?{BLOCKED} (?:to|in|within) {UK}"
    rf"|\b(?:excluding|except|excludes) {UK}|\b{UK} (?:is )?excluded\b{PROMOTION_SCOPE}"
)


def pack_text(text):
    # Normalise a retailer's "10s" unit before parsing multipliers.
    text = re.sub(r"(?<!\d)(\d{1,3})['’]?s(?=\b|x\s*\d)", r"\1 pods ", text)
    text = re.sub(r"\b(\d+)\s*(?:pcs|pk)\b", r"\1 pods", text)
    text = re.sub(
        r"\b(?:twin|double|triple|multi)[ -]?(?:packs?|sleeves?|boxes?)\b", "two boxes", text
    )
    text = re.sub(r"\bsleeves\b", "boxes", text)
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


def entries(value):
    return value if isinstance(value, list) else [value]


def regions(value):
    names = set()
    for entry in entries(value):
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
    if UK_EXCLUDED.search(text):
        return False
    recognised = UK_REGIONS | ALL_REGIONS
    for detail in entries(offer.get("shippingDetails", [])):
        if not isinstance(detail, dict) or detail.get("_conflict"):
            return False
        if "doesNotShip" not in detail:
            continue
        denied = str(detail["doesNotShip"]).strip().casefold().rsplit("/", 1)[-1]
        if denied in {"false", "0"}:
            continue
        destinations = regions(detail.get("shippingDestination"))
        if not destinations or destinations & recognised:
            return False
    if "eligibleRegion" in offer and not regions(offer["eligibleRegion"]) & recognised:
        return False
    if regions(offer.get("ineligibleRegion")) & recognised:
        return False
    return all(
        regions(first or second) & recognised
        for first, second in LIMITED_DESTINATIONS.findall(text)
    )


# Strip only the waived purchasing requirement. Any following machine claim
# still needs to be evaluated independently.
PURCHASE_WAIVER = re.compile(
    r"\b(?:neither (?=[^.!?;]{0,70}\b(?:subscription|minimum|membership|order|purchase)\b)"
    r"[^.!?;]{1,40} nor [^.!?;]{1,40} (?:is|are) (?:required|needed|necessary)|"
    r"no subscription (?:is )?required)\b"
)
MACHINE = r"\bnespresso[®*™\s-]+original(?:line)?\b"


# Excluding a different system does not contradict a positive Original claim.
OTHER_MACHINE = r"(?:(?:nespresso[®*™\s-]+)?vertuo\w*|dolce gusto|a modo mio)"
# "or suitable for" continues a denial. A contrast or a separate affirmative
# clause can instead introduce an independent compatibility statement.
PREDICATE = (
    r"(?:compatible with|works? with|supports?|fits?|[a-z]+(?:-[a-z]+)* for|"
    r"(?:for )?use (?:with|in)|designed to (?:fit|work with))\b"
)
NEW_CLAIM = (
    rf"(?:\b(?:but|however|yet)\b|(?:[,):–—\](]\s*|\s+-\s+|\band\s+)(?!or\b|nor\b){PREDICATE})"
)
OTHER_EXCLUSION = re.compile(
    rf"\b(?:not|incompatible|unsupported|except|excluding|excludes|does not|doesn['’]t)"
    rf"(?: (?:compatible|suitable|work|fit|support|use))?(?: (?:with|on|for|in))? {OTHER_MACHINE}\b"
    # Keep the denial for a whole list, but stop when a new claim starts.
    rf"(?!(?:(?!{NEW_CLAIM})[^.!?;])"
    r"{0,160}\boriginal(?:line)?\b)"
    rf"|\b{OTHER_MACHINE}(?: machines)?(?: is| are)? (?:excluded|unsupported|incompatible|not (?:compatible|supported))\b"
)


def negative_subject(text):
    """Distinguish a negated product claim from a sale involving compatible products."""
    modifiers = r"(?:(?:[a-z]+ly|at all|in fact|even|ever|yet|quite|very|in any way) ){0,4}"
    predicate = (
        rf"(?:works? {modifiers}(?:with|in)|supports?|fits?|"
        rf"(?:is|are|was|were) {modifiers}(?:compatible with|suitable for|designed for)) "
        rf"(?:the )?{MACHINE}"
    )
    sale = re.compile(
        r"\b(?:charges?|pays?|adds?|waives?|imposes?|levies|sells?|applies|apply|"
        r"covers?|includes?|offers?|provides?)\b"
    )
    for clause in re.split(r"[.!?;]|,(?!\s*(?:nor|or)\b)|\b(?:but|however|yet)\b", text):
        negative = re.search(r"\b(?:neither|nor)\b", clause)
        if not negative:
            continue
        subject = clause[negative.end() :].strip()
        claim = re.search(rf"\b{predicate}", subject)
        if not claim:
            continue
        actions = list(sale.finditer(subject, 1, claim.start()))
        if not actions:
            return True
        # Use the nearest transaction, since the seller can itself have a
        # relative clause ("retailer that offers subscriptions charges ...").
        complement = subject[actions[-1].end() : claim.start()].strip()
        if re.search(r"\bto$", complement):
            continue
        # A relative clause may include an attributed claim ("pods
        # that customers say work") or coordinate several properties.
        relative = (
            r"\b(?:that|which|who)\b"
            r"(?: .+ (?:(?:say|report|claim|believe|know|confirm|find|think|"
            r"expect|promise|state|agree|certify|guarantee)s?|and|or))?"
            r"(?: (?:can|could|will|would|should|may|might|must|do|does))? "
            rf"{modifiers}$"
        )
        if re.search(relative, complement + " "):
            continue
        # A condition must lead into the fit predicate. A complete clause
        # ("if you order online") or reduced passive ("if ordered online")
        # ends before it and leaves the original negative subject in scope.
        condition = re.search(r"\b(?:when|if|whenever|where|provided|unless) (.+)$", complement)
        if not condition or re.search(
            r"^\w+ed(?:$| (?:online|offline|\w+ly|in|by|on|from|at)\b)"
            r"|^(?:i|we|you|they|he|she) |\b(?:is|are|was|were|has|have)\b",
            condition[1],
        ):
            return True
    return False


def original_denied(text):
    text = OTHER_EXCLUSION.sub(" ", PURCHASE_WAIVER.sub(" ", text))
    denial = r"\b(?:not|incompatible|unsupported|excluded|excluding|except|(?:does|do|is|are|wo|ca)n['’]t)\b"
    coordinated = (
        r"\b(?:neither|nor) (?:(?:does|do|is|are) (?:it|they|these|the capsules) )?"
        rf"(?:{PREDICATE} |with |for )?(?:the )?{MACHINE}"
    )
    after = (
        r"\b(?:incompatible|unsupported|excluded|"
        r"(?:not|(?:does|do|is|are|wo|ca)n['’]t) (?:supported|compatible|work|fit|suitable))\b"
    )
    return negative_subject(text) or bool(
        re.search(
            rf"{coordinated}|{denial}[^.!?]{{0,40}}{MACHINE}|{MACHINE}[^.!?]{{0,36}}{after}|vertuo|dolce gusto|a modo mio",
            text,
        )
    )


def original_compatible(text):
    return bool(re.search(MACHINE + r"(?! blend)", text)) and not original_denied(text)


def offer_copy(offer):
    offer_text = " ".join(
        unescape(re.sub(r"<[^>]*>", " ", str(offer.get(key) or "")[:2000])).casefold()
        for key in ("name", "description")
    )
    return " ".join(offer_text.split())


MONEY = r"(?:£|gbp)\s*(\d+(?:\.\d{1,2})?)(?!\d|\.\d)"
ONE_OFF = r"\b(?:one[ ‐‑-]off|one[ ‐‑-]time|buy (?:it )?once|single purchase|without (?:subscribing|(?:a )?subscription))\b"
PLAN = r"\b(?:subscriptions?|subscribers?|subscribe(?: (?:and|&) save)?|(?:month|week|year|day)(?:ly)?|every (?:\d+ )?(?:days?|weeks?|months?|years?))\b"
PRICE_LINK = (
    r"(?: (?:purchase|price|cost|is|of|for|with|on|a|an|at|only|monthly|your|our|per))*\s*[:=-]?\s*"
)
BASKET = r"(?:basket|order|spend|purchase|cart)(?: (?:value|amount|spend|sub-?total|total|size))?"
MINIMUM = rf"\b(?:min(?:imum)?\.? {BASKET}|{BASKET} min(?:imum)?)\b"


def amounts(label, text):
    """Read amounts next to a label in either order, without crossing sentences."""
    return {
        Decimal(value) * 100
        for pattern in (label + PRICE_LINK + MONEY, MONEY + PRICE_LINK + label)
        for value in re.findall(pattern, text)
    }


def one_off_price(text, pence):
    regular = amounts(ONE_OFF, text)
    if regular:
        return regular == {pence}
    return pence not in amounts(PLAN, re.sub(r"/\s*(?=(?:month|week|year|day)\b)", " per ", text))


def basket_allowed(offer, text, pence):
    # Only waive the threshold linked to a promotion. An order minimum
    # that also comes with free delivery still applies to the purchase.
    threshold = rf"(?:{MINIMUM}{PRICE_LINK}{MONEY}|{MONEY}{PRICE_LINK}{MINIMUM})"
    free = r"free[ -](?:delivery|shipping|postage)\b"
    text = re.sub(r"\bmin\. ", "minimum ", text)
    for match in re.finditer(threshold, text):
        before, after = text[: match.start()], text[match.end() :]
        if (
            re.search(r"\bno (?:longer )?$", before)
            or re.search(
                rf"\b{free}(?: (?:on|with|for|requires|a|an|orders|over|of))*[: ]+$", before
            )
            or re.match(rf" (?:required )?(?:for|to (?:get|qualify for)) {free}", after)
            or re.match(r" (?:is )?(?:waived|not required)\b", after)
        ):
            continue
        if pence is None or Decimal(match[1] or match[2]) * 100 > pence:
            return False
    if "eligibleTransactionVolume" not in offer:
        return True
    volume = offer["eligibleTransactionVolume"]
    if (
        not isinstance(volume, dict)
        or volume.get("_conflict")
        or volume.get("priceCurrency", "GBP") != "GBP"
        or pence is None
        or not {"minPrice", "maxPrice", "price"}.intersection(volume)
    ):
        return False
    try:
        price = Decimal(pence) / 100
        low = Decimal(str(volume.get("minPrice", 0)))
        high = Decimal(str(volume.get("maxPrice", price)))
        return (
            low.is_finite()
            and high.is_finite()
            and 0 <= low <= price <= high
            and Decimal(str(volume.get("price", price))) == price
        )
    except ArithmeticError:
        return False


def current_offer(offer, now):
    # Date-only bounds include the whole UK calendar day. Timestamped
    # bounds retain their offset, defaulting to the market's local time.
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
        uk = ZoneInfo("Europe/London")
        if len(raw) == 10:
            current, bound = now.astimezone(uk).date(), bound.date()
        else:
            current = now
            if bound.tzinfo is None:
                bound = bound.replace(tzinfo=uk)
        if field in {"validFrom", "availabilityStarts"}:
            if current < bound:
                return False
        elif current > bound:
            return False
    return True


def comparison_price(spec):
    kind = spec.get("priceType")
    if isinstance(kind, dict):
        kind = kind.get("@id")
    return str(kind).rsplit("/", 1)[-1] in {"StrikethroughPrice", "ListPrice", "MSRP", "SRP"}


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


def public_price(spec, now):
    return "validForMemberTier" not in spec and pack_rate(spec) and current_offer(spec, now)


def eligible_spec(spec, pence, now):
    text = offer_copy(spec)
    return (
        public_price(spec, now)
        and ("eligibleQuantity" not in spec or allows_one_box(spec["eligibleQuantity"]))
        and basket_allowed(spec, text, pence)
        and allows_uk(spec, text)
        and one_off_price(text, pence)
        and not SUBSCRIPTION_REQUIRED.search(text)
    )


def available_price(offer, pence, now):
    if not public_price(offer, now):
        return False
    # No specification is required for a standalone Offer price. Where
    # specifications describe that same price, at least one must allow a
    # current, public purchase. Ignore unrelated currencies and comparisons.
    matched = False
    available = False
    for spec in entries(offer.get("priceSpecification", [])):
        if not isinstance(spec, dict) or spec.get("_conflict"):
            return False
        if comparison_price(spec) or spec.get("priceCurrency", "GBP") != "GBP":
            continue
        if "price" in spec:
            try:
                amount = Decimal(str(spec["price"]))
                if not amount.is_finite():
                    return False
                if amount * 100 != pence:
                    continue
            except ArithmeticError:
                return False
        else:
            # Terms without an amount can restrict the offer, but cannot
            # establish a second, unrestricted price.
            if not eligible_spec(spec, pence, now):
                return False
            continue
        matched = True
        if eligible_spec(spec, pence, now):
            available = True
    return not matched or available


def restrictions(offer, text, offer_text, pack, pence, *, uk=True):
    issues = []
    text = " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())
    combined = text + ". " + offer_text
    if decaf_conflict(str(offer.get("name", "")).casefold(), offer_text):
        issues.append("Check decaf coffee pods")
    if offer.get("_conflict"):
        issues.append("Check linked offer terms")
    if not available_price(offer, pence, datetime.now(UTC)):
        issues.append("Check current non-member price")
    if not one_off_price(combined, pence):
        issues.append("Check one-off price")
    if not basket_allowed(offer, combined, pence):
        issues.append("Check basket spend")
    _, product_bundle = pack_evidence(pack_text(text))
    offer_packs, offer_bundle = pack_evidence(pack_text(offer_text))
    if product_bundle or offer_bundle or offer_packs - {pack}:
        issues.append("Check single ten-pack" if pack == 10 else "Check single pack")
    if "eligibleQuantity" in offer and not allows_one_box(offer["eligibleQuantity"]):
        issues.append("Check one-box offer quantity")
    if SUBSCRIPTION_REQUIRED.search(offer_text):
        issues.append("Subscription-only offer")
    if not uk or not allows_uk(offer, combined):
        issues.append("Check UK market")
    return issues

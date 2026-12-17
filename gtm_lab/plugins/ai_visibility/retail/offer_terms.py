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


def restrictions(offer, text, offer_text, pack, *, uk=True):
    issues = []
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

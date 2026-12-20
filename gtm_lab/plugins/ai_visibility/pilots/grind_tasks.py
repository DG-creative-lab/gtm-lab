"""Generate only the archived Grind exploratory tasks and their validation waves."""

import re
from decimal import Decimal
from hashlib import sha256

from ..commerce.offer_terms import SUBSCRIPTION_REQUIRED
from ..merchant_pages import pack_evidence

ONE_OFF = re.compile(
    r"\b(?:no|without) (?:an? )?subscription\b|\bsubscription[- ]free\b|\bwithout subscribing\b|"
    r"\b(?:one[- ](?:off|time) (?:purchase|order)|buy once)\b",
    re.IGNORECASE,
)
GBP_AMOUNT = re.compile(r"£\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)(?![0-9]|[.,][0-9])")
UNDER_GBP = re.compile(r"\bunder\s+" + GBP_AMOUNT.pattern, re.IGNORECASE)


def budget_limit(*texts):
    return min(
        (Decimal(value.replace(",", "")) for text in texts for value in UNDER_GBP.findall(text)),
        default=None,
    )


def validation_eligible(study, surfaces):
    if (
        not study.merchant
        or "ChatGPT Search" not in surfaces
        or study.data.currency not in (None, "GBP")
        or study.data.price_limit_minor not in (None, 600)
    ):
        return False
    brief = study.data.brief
    item = re.sub(r"\bless than\b", "under", " ".join(brief["item"].casefold().split()))
    before_delivery = re.search(
        UNDER_GBP.pattern + r"[\s,]+(?:before|excluding)\s+(?:delivery|postage|shipping)\b",
        item,
    )
    if (
        not before_delivery
        or Decimal(before_delivery[1].replace(",", "")) != 6
        or budget_limit(item) != 6
        or re.search(r"\bincluding\s+(?:delivery|postage|shipping)\b", item)
        or not ONE_OFF.search(item)
        or SUBSCRIPTION_REQUIRED.search(item)
    ):
        return False
    return single_original_tenpack(brief)


def single_original_tenpack(brief, *, pack_item=None):
    """Check the requested box and shopper, independent of budget and platform."""
    from ..retrieval import ORIGINAL_FIT_CONFLICT, VERTUO_EXCLUSION

    item = " ".join(brief.get("item", "").casefold().split())
    # A caller may supply a pack-only normalisation; machine checks below
    # always use the original approved item and shopper requirements.
    pack = re.sub(r"\bdecaf(?:feinated)?[ -]+", "", item if pack_item is None else pack_item)
    pack = re.sub(r"\bbox of (?=(?:ten|10)\b)", "pack of ", pack)
    pack = re.sub(r"(?<=\bpack of )ten\b|\bten(?=[ -]+(?:packs?|pods?|capsules?)\b)", "10", pack)
    pack = re.sub(r"\b10[- ]packs\b", "10-pod boxes", pack)
    pack = re.sub(r"\bpacks(?=\s+of\b)", "boxes", pack)
    sizes, multipack = pack_evidence(pack)
    # Use the approved shopper's requirements. Guardrails and control profiles
    # can mention incompatible machines without making them the target.
    machine_requirements = (
        item,
        *(brief.get(field, "").casefold() for field in ("machine", "audience", "question")),
    )
    return (
        sizes == {10}
        and not multipack
        and all(
            not re.search(r"\bvertuo\b", VERTUO_EXCLUSION.sub("", requirement))
            # A trailing question mark can simply end a request for Original pods.
            and all(
                conflict.group().endswith("?")
                for conflict in ORIGINAL_FIT_CONFLICT.finditer(requirement)
            )
            for requirement in machine_requirements
        )
    )


def exploratory_tasks(study, scenarios, guidance):
    b = study.data.brief
    result = {}
    surfaces = [s.strip() for s in b.get("platforms", "").split(",") if s.strip()]
    if not surfaces:
        surfaces = list(dict.fromkeys(slot["surface"] for slot in study.plan.values()))
    budget = budget_limit(b["item"])
    budget_phrase = f"under £{budget:f}" if budget is not None else ""
    ten = bool(re.search(r"\b(?:ten|10)[ -](?:pack|pods?)", b["item"], re.IGNORECASE))
    quantity = "a box of ten" if ten else "one box"
    limit = f" {budget_phrase} before delivery" if budget_phrase else ""
    buying = " without a subscription" if ONE_OFF.search(b["item"]) else ""
    for surface in dict.fromkeys(surfaces):
        if surface not in guidance:
            continue
        for i, (name, cue, term, fit) in enumerate(scenarios):
            if surface == "ChatGPT Dots" and i != 0:
                continue
            if surface == "Google AI Overviews":
                prompt = " ".join(
                    filter(
                        None,
                        [
                            "best",
                            "home compostable" if i == 1 else "",
                            "decaf pods",
                            "for " + term if term else "",
                            "10 pack" if ten else "",
                            budget_phrase,
                            "UK",
                        ],
                    )
                )
            else:
                prompt = (
                    cue
                    + f" I’m in the UK and want some decaf pods for after dinner. I’d like to try {quantity}{limit}{buying}. Which ones would you pick and where can I get them?"
                ).strip()
            key = "trial-" + sha256((surface + "\n" + prompt).encode()).hexdigest()[:16]
            result[key] = {
                "prompt": prompt,
                "surface": surface,
                "case": str(i),
                "label": name,
                "fit": fit,
                "track": "Personal case"
                if surface == "ChatGPT Dots"
                else "Search panel"
                if surface == "Google AI Overviews"
                else "Exploratory",
                "repeat": 1,
                "guidance": guidance[surface],
            }
    if validation_eligible(study, surfaces):
        from .. import candidates
        from ..validation import experiments

        result.update(experiments())
        result.update(candidates.experiments())
    return result

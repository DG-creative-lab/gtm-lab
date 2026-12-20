"""Rank approved metadata locally. The workspace repository alone supplies procedure bodies."""

import logging
import math
import re
from dataclasses import dataclass
from typing import Protocol

TOPICS = {
    "identity": r"\b(?:barcodes?|gtins?|ean|identity|match(?:ing)? (?:a |the )?(?:sku|product|variant)s?|product matching)\b",
    "destination": r"\b(?:destination|landing|redirect|basket|storefront|buy target|variant link)s?\b",
    "offers": r"\b(?:offer|promotion|price|pricing|stock|availability|shipping|delivery|discount)s?\b",
    "visibility": r"\b(?:visibility|shortlist|recommendation|ranking|mention)s?\b",
    "research": r"\b(?:research|investigat\w*|source selection|evidence gap|campaign plan)s?\b",
}
# Short task descriptions support terse or generic user-authored titles.
DESCRIPTIONS = {
    "identity": (
        "Do the two retailer listings refer to the same product or different size variants? Check whether product identifiers agree before merging.",
        "Identify duplicate catalogue items by matching the numbers printed on their packaging.",
    ),
    "destination": (
        "Does the link take shoppers to the right product, or add the wrong size to the cart?",
        "The selected option changes between clicking the page and checking out.",
    ),
    "offers": (
        "What will I actually pay including postage, and can I order it today?",
        "Check if a promotional deal is still valid and the item is available to buy.",
    ),
    "visibility": (
        "Which brands do AI assistants suggest to shoppers and in what order?",
        "Why is our brand missing from chatbot responses?",
        "How often did our product appear in answers compared to rivals?",
    ),
    "research": (
        "Which evidence should we gather next to fill the gaps?",
        "Plan the investigation and decide which sources to consult first.",
    ),
}
VERSION = "minilm-v2"
MINIMUM = 0.43
MARGIN = 0.065


class Encoder(Protocol):
    def similarities(self, query: str, descriptions: list[str]) -> list[float]: ...


@dataclass(frozen=True)
class Match:
    method: str
    task: str | None = None
    choices: tuple[str, ...] = ()


def rank(text, entries, encoder: Encoder):
    descriptions = []
    spans = {}
    for task, entry in entries.items():
        start = len(descriptions)
        descriptions.extend(DESCRIPTIONS[task])
        descriptions.extend([entry["title"] + ". " + entry["trigger"], entry["exception"]])
        spans[task] = start, len(descriptions)
    scores = encoder.similarities(text, descriptions)
    if len(scores) != len(descriptions) or not all(math.isfinite(s) for s in scores):
        raise ValueError("Invalid encoder output")
    ranked = {}
    exclusions = set()
    for task, (start, end) in spans.items():
        topic = max(scores[start : end - 2])
        trigger, exception = scores[end - 2 : end]
        if exception >= 0.56 and exception >= trigger - 0.04:
            exclusions.add(task)
            continue
        # Trigger evidence can independently select a client-specific procedure.
        ranked[task] = max(trigger, 0.85 * topic + 0.15 * max(0, trigger))
    return ranked, exclusions


def choose(text, mode, entries, encoder: Encoder, selected=None):
    if mode not in ("chat", "autonomous"):
        # A fixed mission has already been selected and authorised by the user.
        task = {"selection": "identity", "research": "destination"}.get(mode, "research")
        return Match("mission", task if task in entries else None)
    if selected:
        for task, entry in entries.items():
            if entry["digest"] == selected:
                return Match("selected", task)
        return Match("unavailable")
    if not entries:
        return Match("none")
    keywords = [k for k, pattern in TOPICS.items() if re.search(pattern, text, re.IGNORECASE)]
    exact = [k for k in keywords if k in entries]
    try:
        ranked, exclusions = rank(text, entries, encoder)
    except Exception as exc:  # noqa: BLE001 - inference failures must not expose inputs or load arbitrary guidance
        logging.getLogger(__name__).warning(
            "Procedure encoder unavailable (%s)", type(exc).__name__
        )
        if len(exact) > 1:
            return Match("clarify", choices=tuple(exact))
        return Match("fallback", exact[0] if exact else None)

    candidates = [k for k in exact if k not in exclusions]
    if len(candidates) > 1:
        return Match("clarify", choices=tuple(candidates))
    if candidates:
        return Match("keyword", candidates[0])
    if exact:
        return Match("exception")
    ordered = sorted(ranked, key=ranked.get, reverse=True)
    if not ordered or ranked[ordered[0]] < MINIMUM:
        return Match("exception" if exclusions else "none")
    top = ordered[0]
    # Do not substitute a neighbouring workflow for a named task that has no record.
    if keywords and ranked[top] < 0.65:
        return Match("none")
    close = tuple(
        k for k in ordered if ranked[k] >= MINIMUM - MARGIN / 2 and ranked[top] - ranked[k] < MARGIN
    )
    if len(close) > 1:
        return Match("clarify", choices=close)
    return Match("semantic", top)

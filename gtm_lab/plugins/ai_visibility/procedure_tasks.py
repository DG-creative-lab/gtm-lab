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
VERSION = "minilm-v3"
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
        # Trigger evidence can independently select a client-specific procedure.
        ranked[task] = max(trigger, 0.85 * topic + 0.15 * max(0, trigger))
    return ranked, exclusions


def stated_exception(text: str, exception: str) -> bool | None:
    """Match direct exclusions even inside a long brief. None leaves the semantic check in charge."""
    subject = re.fullmatch(
        r"(?:exclude|except(?: for)?|does not apply to)\s+(.+?)[.!]?",
        exception.strip(),
        re.IGNORECASE,
    )
    if not subject:
        return None
    words = re.findall(r"\w+", subject[1].casefold())
    if not words:
        return None
    # Accept regular singular/plural differences at the end of a category name.
    last = words[-1]
    if len(last) > 3 and not last.endswith(("ss", "us", "is")):
        words[-1] = last.removesuffix("s") + "s?"
    phrase = r"\b" + r"[\s\u2010-\u2015\u2212-]+".join(words) + r"\b"
    negated = False
    for clause in re.split(r"[.!?;,\n]|\b(?:but|however)\b", text.casefold()):
        for match in re.finditer(phrase, clause):
            prefix = clause[: match.start()].rstrip()
            if re.search(
                r"(?:\b(?:no|not|never|without|excluding)|n['’]t)(?:\s+(?:a|an|the|any|from|for|by|sold|on)){0,4}$",
                prefix,
            ):
                negated = True
            else:
                return True
    return False if negated else None


def choose(text, mode, entries, encoder: Encoder, selected=None):
    forced = None
    if mode not in ("chat", "autonomous"):
        task = {"selection": "identity", "research": "destination"}.get(mode, "research")
        if task not in entries:
            return Match("mission")
        forced = Match("mission", task)
    elif selected:
        task = next((k for k, v in entries.items() if v["digest"] == selected), None)
        if task is None:
            return Match("unavailable")
        forced = Match("selected", task)
    if not entries:
        return Match("none")
    if forced:
        entries = {task: entries[task]}

    keywords = [k for k, pattern in TOPICS.items() if re.search(pattern, text, re.IGNORECASE)]
    exact = [k for k in keywords if k in entries]
    stated = {k: stated_exception(text, e["exception"]) for k, e in entries.items()}
    excluded = {k for k, v in stated.items() if v}
    try:
        ranked, semantic = rank(text, entries, encoder)
        excluded.update(k for k in semantic if stated[k] is None)
    except Exception as exc:  # noqa: BLE001 - do not expose inputs or fail open on explicit exclusions
        logging.getLogger(__name__).warning(
            "Procedure encoder unavailable (%s)", type(exc).__name__
        )
        ranked = {}

    if forced:
        return Match("exception") if forced.task in excluded else forced
    if exact:
        candidates = tuple(k for k in exact if k not in excluded)
        if not candidates:
            return Match("exception")
        if len(candidates) > 1:
            return Match("clarify", choices=candidates)
        return Match("keyword" if ranked else "fallback", candidates[0])
    if not ranked:
        return Match("exception" if excluded else "fallback")
    ordered = sorted(ranked, key=ranked.get, reverse=True)
    top = ordered[0]
    # An excluded winner cannot redirect the user to a weaker unrelated workflow.
    if top in excluded:
        return Match("exception")
    if ranked[top] < MINIMUM or (keywords and ranked[top] < 0.65):
        return Match("exception" if excluded and ranked[top] < MINIMUM else "none")
    close = tuple(
        k
        for k in ordered
        if k not in excluded
        and ranked[k] >= MINIMUM - MARGIN / 2
        and ranked[top] - ranked[k] < MARGIN
    )
    if len(close) > 1:
        return Match("clarify", choices=close)
    return Match("semantic", top)

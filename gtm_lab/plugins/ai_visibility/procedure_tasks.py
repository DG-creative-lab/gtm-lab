"""Map a scoped workspace procedure to the current visibility task."""

import re

TOPICS = {
    "identity": r"\b(?:barcodes?|gtins?|ean|identity|match(?:ing)? (?:a |the )?(?:sku|product|variant)s?|product matching)\b",
    "destination": r"\b(?:destination|landing|redirect|basket|storefront|buy target|variant link)s?\b",
    "offers": r"\b(?:offer|promotion|price|pricing|stock|availability|shipping|delivery|discount)s?\b",
    "visibility": r"\b(?:visibility|shortlist|recommendation|ranking|mention)s?\b",
    "research": r"\b(?:research|investigat\w*|source selection|evidence gap|campaign plan)s?\b",
}


def procedure_task(text, mode):
    if mode != "chat":
        return {"selection": "identity", "research": "destination"}.get(mode, "research")
    for task, pattern in TOPICS.items():
        if re.search(pattern, text, re.IGNORECASE):
            return task
    return None

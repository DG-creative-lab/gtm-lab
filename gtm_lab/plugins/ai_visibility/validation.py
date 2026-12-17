"""Prospective wave 1. Scoring never calls the ranker or changes saved predictions."""

import json
import re
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from .feedback import destination
from .merchant_pages import HOUSE

LOCK = Path(__file__).resolve().parents[3] / "data/examples/chatgpt-holdout-v1.json"
SURFACE = "ChatGPT Search"
TRACK = "Validation"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def frozen():
    data = json.loads(LOCK.read_text())
    seal = data.pop("digest")
    if digest(data) != seal:
        raise ValueError("Validation predictions failed the integrity check.")
    return {**data, "digest": seal}


def experiments():
    return {
        q["id"]: {
            "surface": SURFACE,
            "track": TRACK,
            "case": "1" if q["home"] else "0",
            "label": q["label"],
            "prompt": q["prompt"],
            "fit": "Fits",
            "repeat": 1,
            "guidance": "Use a new signed-out ChatGPT Search chat. Send only this question. Save the first answer, organic order, exact product names and visible links. Keep the predictions hidden until review.",
        }
        for q in frozen()["questions"]
    }


def check_time(at):
    if not datetime.fromisoformat(frozen()["sealed_at"]) < at <= datetime.now(UTC):
        raise ValueError(
            "A validation answer must be observed after the forecast was sealed and no later than now."
        )


def cards(lines):
    organic = [line for line in lines if line["role"] == "Recommended"]
    if {line["rank"] for line in organic} != set(range(1, len(organic) + 1)):
        raise ValueError("Enter consecutive organic display ranks starting at one.")
    return sorted(organic, key=lambda line: line["rank"])[:3]


def identify(line, wave):
    """Name match is independent of seller. Missing or ambiguous evidence earns no point."""
    text = " ".join(re.sub(r"https?://\S+", "", line["quote"]).casefold().split())
    if re.search(r"\bvertuo\b", text) or not re.search(
        r"\b(?:decaf|decaff|decaffeinated|decaffeinato|decaffeinata|dek)\b", text
    ):
        return None
    if any(n != "10" for n in re.findall(r"\b(\d+)[ -]*(?:pods?|capsules?|pack)\b", text)):
        return None
    keys = [key for key, pattern in wave["patterns"].items() if re.search(pattern, text)]
    if len(keys) != 1:
        return None
    return keys[0]


def classify(lines, wave):
    result = []
    seen = set()
    for line in cards(lines):
        key = identify(line, wave)
        if key in seen:
            key = None
        seen.add(key)
        urls = {wave["offers"][key]["url"]} if key else set()
        if key == "grind":
            urls.add(HOUSE)
        result.append(
            {"id": key, "link": bool(key and destination(line) in urls), "pick": line["pick"]}
        )
    return result


def score(order, actual):
    hits = [i for i, card in enumerate(actual) if card["id"] == order[i]]
    return {
        "exact": len(hits),
        "overlap": len(set(order) & {c["id"] for c in actual}),
        "first": int(0 in hits),
        "linked": sum(actual[i]["link"] for i in hits),
        "grind": int(("grind" in order) == any(c["id"] == "grind" for c in actual)),
    }

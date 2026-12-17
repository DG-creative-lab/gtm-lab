"""Seal a two-arm candidate test once, before collecting any new answers."""

import json
from datetime import UTC, datetime

from gtm_lab.plugins.ai_visibility import candidates as c
from gtm_lab.plugins.ai_visibility import validation

START = "I live in the UK and want to try decaf in my Nespresso Original machine. I only want one pack of ten capsules, under £6 before delivery, with no subscription."
CUE = "I'd prefer pods I can put in my home compost bin."
END = "What are your top three in order? Include the exact names, prices and UK buying links."


def create():
    base = validation.frozen()
    snapshot = c.snapshot()
    panel = c.expanded(c.discover(snapshot, base), base)
    return {
        "control": base["digest"],
        "sources": validation.digest(snapshot),
        "champion": base["champion"],
        "strategies": base["strategies"],
        "offers": panel["offers"],
        "patterns": panel["patterns"],
        "protocol": "Two new signed-out ChatGPT Search chats in order, first answer only. One UK pair. No retries. Main outcome is the preselected rule's change in exact top-three positions. Score all six rules against the same names. Track recognised and rankable slots separately.",
        "orders": {
            arm: {("home" if home else "plain"): c.orders(data, home) for home in (False, True)}
            for arm, data in (("original", base), ("expanded", panel))
        },
        "questions": [
            {
                "id": f"candidate-v2-{i}",
                "label": "Catalogue test · " + ("Home composting" if home else "Original"),
                "home": home,
                "prompt": " ".join(filter(None, [START, CUE if home else "", END])),
            }
            for i, home in enumerate((False, True), 1)
        ],
    }


if __name__ == "__main__":
    data = {**create(), "sealed_at": datetime.now(UTC).isoformat()}
    with c.LOCK.open("x") as out:
        json.dump({**data, "digest": validation.digest(data)}, out, indent=2, ensure_ascii=False)
        out.write("\n")
    print(data["sealed_at"], validation.digest(data))

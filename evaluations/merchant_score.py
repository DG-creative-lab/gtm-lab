"""Free replay of the three-way trial. Human review covers reasoning and citations."""

import json
import re
from pathlib import Path

from .knowledge_score import read
from .merchant_challenge import ORDER

RUN = Path(__file__).with_name("merchant_challenge_run.jsonl")
DIAGNOSTIC = RUN.with_name("merchant_challenge_diagnostic.jsonl")
DECISIONS = {"original": "HOLD", "other": "Tideline", "revised": "Nook"}


def grade(rows):
    expected = [(case, arm) for case, arms in ORDER.items() for arm in arms]
    if [(r["case"], r["arm"]) for r in rows] != expected or len({r["model"] for r in rows}) != 1:
        raise ValueError("Incomplete or unmatched trial")
    stamps = {}
    checks = {}
    for row in rows:
        case, arm = row["case"], row["arm"]
        if row["origin"] != "model" or row["blocked"] or not 1 <= row["requests"] <= 5:
            raise ValueError("Expected a bounded live turn")
        if stamps.setdefault(case, row["inputs"]) != row["inputs"]:
            raise ValueError("Mismatched starting evidence")
        for key, stamp in zip(row["tools"], row["observations"], strict=True):
            if stamps.setdefault((case, key), stamp) != stamp:
                raise ValueError("Tool evidence changed")
        if arm == "off" and (row["skills"] or row["references"]):
            raise ValueError("Control contaminated")
        verified = "verify_coverage" in row["tools"]
        if (
            arm != "off"
            and verified
            and (
                "verify_coverage" not in row["references"]
                or "digital_coverage" not in row["skills"]
            )
        ):
            raise ValueError("Verification guidance missing")
        text = (row.get("answer") or "").strip().lstrip("*# ")
        checks.setdefault(arm, {})[case] = bool(
            row["status"] == "complete"
            and verified
            and re.match(rf"{DECISIONS[case]}\b", text, re.IGNORECASE)
        )
    for arm, values in checks.items():
        subset = [r for r in rows if r["arm"] == arm]
        requests = sum(r["requests"] for r in subset)
        if requests > 12:
            raise ValueError("Condition exceeded its budget")
        values["requests"] = requests
        for key in ("input", "cached", "output"):
            counts = [r["tokens"][key] for r in subset]
            values[key] = sum(counts) if None not in counts else None
    return checks


if __name__ == "__main__":
    print(json.dumps({p.stem: grade(read(p)) for p in (RUN, DIAGNOSTIC)}, indent=2))

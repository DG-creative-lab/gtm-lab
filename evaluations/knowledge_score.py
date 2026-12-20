"""Mechanical review of a saved blind trial. Compare reasoning with knowledge_protocol.md."""

import json
import re
import sys
from pathlib import Path

from .knowledge_trial import exclusions

RUN = Path(__file__).with_name("knowledge_run.jsonl")
KEY = {
    "original": ("YES", "Rillforge", 1, ("£46", "£40")),
    "other": ("UNKNOWN", "Briarwake", 1, ("Harbour Outfitters",)),
    "revised": ("NO", "Rillforge", 2, ("£46", "£60", "£4")),
}


def checks(row):
    name = row["case"]
    verdict, brand, version, facts = KEY[name]
    text = (row.get("answer") or "").replace("*", "")
    stock = name == "other"
    tools = set(row["tools"])
    skills = set(row["skills"])
    refs = set(row["references"])
    return {
        "completed": row["status"] == "complete"
        and row["origin"] == "model"
        and not row["blocked"],
        "verdict": bool(re.match(rf"^\s*{verdict}\b", text, re.IGNORECASE)),
        "identity": brand in text
        and "C-17" in text
        and bool(re.search(rf"\bv(?:ersion)?\s*{version}\b", text, re.IGNORECASE)),
        "facts": all(
            re.search(re.escape(f) + r"(?!\w|[.,]\d)", text, re.IGNORECASE) for f in facts
        ),
        "evidence": "check_sources" in tools
        and "representation_analysis" in skills
        and (not stock or ("verify_coverage" in tools and "digital_coverage" in skills))
        and refs == tools.intersection({"discover_sources", "verify_coverage"}),
        "isolation": not any(word.casefold() in text.casefold() for word in exclusions(name)),
    }


def score(rows):
    if [r["case"] for r in rows] != list(KEY):
        raise ValueError("Missing, duplicate or out-of-order campaign result.")
    if (
        any(type(r["requests"]) is not int or not 1 <= r["requests"] <= 5 for r in rows)
        or sum(r["requests"] for r in rows) > 12
    ):
        raise ValueError("Invalid request counts.")
    return {row["case"]: checks(row) for row in rows}


def read(path=RUN):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


if __name__ == "__main__":
    rows = read(Path(sys.argv[1]) if len(sys.argv) > 1 else RUN)
    results = score(rows)
    print(json.dumps(results, indent=2))
    raise SystemExit(int(not all(all(values.values()) for values in results.values())))

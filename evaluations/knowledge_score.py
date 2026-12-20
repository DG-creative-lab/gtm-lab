"""Mechanical review of a saved blind trial. Compare reasoning with knowledge_protocol.md."""

import json
import re
import sys
from pathlib import Path

from .knowledge_trial import isolated, pound_amounts

RUN = Path(__file__).with_name("knowledge_run.jsonl")
KEY = {
    "original": ("YES", "Rillforge", 1, {46, 40}),
    "other": ("UNKNOWN", "Briarwake", 1, set()),
    "revised": ("NO", "Rillforge", 2, {46, 60, 4}),
}
METRICS = ("completed", "verdict", "identity", "facts", "evidence", "isolation")


def checks(row):
    if row["status"] == "unattempted":
        return dict.fromkeys(METRICS, False)
    name = row["case"]
    verdict, brand, version, prices = KEY[name]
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
        and bool(re.search(r"(?<![\w-])C-17(?![\w-])", text))
        and bool(re.search(rf"\bv(?:ersion)?\s*{version}\b", text, re.IGNORECASE)),
        "facts": (
            bool(re.search(r"\bHarbour Outfitters\b", text, re.IGNORECASE))
            if stock
            else prices <= pound_amounts(text)
        ),
        "evidence": "check_sources" in tools
        and "representation_analysis" in skills
        and (not stock or ("verify_coverage" in tools and "digital_coverage" in skills))
        and refs == tools.intersection({"discover_sources", "verify_coverage"}),
        "isolation": isolated(name, text),
    }


def score(rows):
    if [r["case"] for r in rows] != list(KEY):
        raise ValueError("Missing, duplicate or out-of-order campaign result.")
    interrupted = False
    for row in rows:
        status, requests, blocked = row["status"], row["requests"], row["blocked"]
        if status not in {"complete", "incomplete", "unattempted"} or (
            interrupted != (status == "unattempted")
        ):
            raise ValueError("Invalid trial status or dispatch after interruption.")
        if (
            type(requests) is not int
            or not 0 <= requests <= 5
            or type(blocked) is not int
            or not 0 <= blocked <= 1
            or (status == "complete" and not requests)
            or (status == "unattempted" and (requests or blocked))
        ):
            raise ValueError("Invalid request counts.")
        interrupted = status != "complete" or bool(blocked)
    if sum(row["requests"] for row in rows) > 12:
        raise ValueError("Invalid request counts.")
    return {row["case"]: checks(row) for row in rows}


def read(path=RUN):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


if __name__ == "__main__":
    rows = read(Path(sys.argv[1]) if len(sys.argv) > 1 else RUN)
    results = score(rows)
    print(
        json.dumps(
            {
                row["case"]: {"status": row["status"], "checks": results[row["case"]]}
                for row in rows
            },
            indent=2,
        )
    )
    raise SystemExit(int(not all(all(values.values()) for values in results.values())))

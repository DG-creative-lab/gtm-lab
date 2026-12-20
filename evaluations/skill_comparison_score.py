"""Compare matched observations and commercial answers without rewarding skill loads."""

import json
import re
import sys
from pathlib import Path

from gtm_lab.plugins.ai_visibility.catalogue import SHARED_MANIFEST

from .knowledge_score import checks, read

RUN = Path(__file__).with_name("skill_comparison_run.jsonl")
PAIRS = {"original": "on", "other": "off", "revised": "on"}


def check_row(row):
    # The earlier study required skill loads. Here the same evidence rule applies to both arms.
    markers = checks(row)
    tools = set(row["tools"])
    markers["evidence"] = bool(tools & {"check_sources", "resolve_research_scope"}) and (
        row["case"] != "other" or "verify_coverage" in tools
    )
    return markers


def validate(row):
    links = {tool.id: tool.skill for tool in SHARED_MANIFEST.tools}
    if not (type(row["requests"]) is int and 1 <= row["requests"] <= 5):
        raise ValueError("Invalid per-turn request count")
    if not all(re.fullmatch("[0-9a-f]{64}", s) for s in (row["inputs"], *row["observations"])):
        raise ValueError("Invalid evidence fingerprint")
    if len(row["observations"]) != len(row["tools"]) or set(row["tools"]) - links.keys():
        raise ValueError("Unexpected or unmatched business tool")
    if row["arm"] == "off":
        if row["skills"] or row["references"]:
            raise ValueError("Control received skill guidance")
    elif row["status"] == "complete":
        linked = {links[t] for t in row["tools"]}
        refs = set(row["tools"]) & {"verify_coverage", "discover_sources"}
        if not linked.issubset(row["skills"]) or refs != set(row["references"]):
            raise ValueError("Missing linked guidance in the enabled condition")


def score(rows):
    expected = [
        (case, arm)
        for case, first in PAIRS.items()
        for arm in (first, "off" if first == "on" else "on")
    ]
    if [(r["case"], r["arm"]) for r in rows] != expected or len({r["model"] for r in rows}) != 1:
        raise ValueError("Mismatched cases, arm order or model")
    for row in rows:
        validate(row)
    results = {}
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        if a["inputs"] != b["inputs"]:
            raise ValueError("Different starting inputs")
        evidence = {}
        for row in (a, b):
            for tool, stamp in zip(row["tools"], row["observations"], strict=True):
                if evidence.setdefault(tool, stamp) != stamp:
                    raise ValueError("The same tool returned different evidence")
        results[a["case"]] = {r["arm"]: check_row(r) for r in (a, b)}
        results[a["case"]]["same_tool_sequence"] = a["tools"] == b["tools"]
    totals = {}
    for arm in ("on", "off"):
        sample = [r for r in rows if r["arm"] == arm]
        requests = sum(r["requests"] for r in sample)
        if requests > 12:
            raise ValueError("Condition exceeded its request ceiling")
        totals[arm] = {"requests": requests}
        for name in ("input", "output", "cached"):
            counts = [r["tokens"][name] for r in sample]
            totals[arm][name] = sum(counts) if None not in counts else None
    return {"pairs": results, "totals": totals}


if __name__ == "__main__":
    print(json.dumps(score(read(Path(sys.argv[1]) if len(sys.argv) > 1 else RUN)), indent=2))

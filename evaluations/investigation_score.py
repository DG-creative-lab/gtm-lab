"""Replay the fixed investigation protocol without a provider or a live site."""

import json
from pathlib import Path

from .investigation_cases import CASES
from .investigation_trial import ORDER, Investigation
from .knowledge_score import read
from .skill_comparison import digest

RUN = Path(__file__).with_name("investigation_run.jsonl")
# Keep the evaluated procedure revisions stable across later catalogue changes.
PROCEDURES = {
    "source_selection": "7fa1c1938d7bb7a15365ff1c552c838076427bf0020309ab797c9544c414c959",
    "research_programme": "88c037a63ec6db509d1a7f99ca3fcd82266134cdcb4a92661c8f6e0929b1f236",
}

# Independent of the offline scripts. Each alternative is a sufficient set, in any order.
KEY = {
    "timer": ("verified", [{"stockists", "grain", "pixel"}]),
    "winder": ("reconcile", [{"willow", "birch"}, {"willow", "reed"}]),
    "plate": ("storefront", [{"long_page", "short_page", "catalogue"}]),
    "press": ("unresolved", [{"small", "large"}]),
}


def verify(row):
    name, arm = row["case"], row["arm"]
    case = CASES[name]
    mission = Investigation(name, "off")
    reads, plans = row["reads"], row["plans"]
    if not 1 <= len(reads) <= 4 or len(plans) != len(reads) + 1:
        raise ValueError("Incomplete or excessive reads")
    if (
        not row["model"]
        or row["status"] != "complete"
        or row["error"]
        or row["message"]
        or row["origin"] != "model"
        or row["requests"] != row["responses"]
        or row["requests"] != len(plans)
        or row["inputs"] != mission.snapshot
    ):
        raise ValueError("Unmatched evidence or incomplete model receipt")
    expected = [[case.skill, reads[0]]] if arm == "on" else []
    if row["loads"] != expected or row["skill_digest"] != (
        PROCEDURES[case.skill] if expected else None
    ):
        raise ValueError("Wrong procedure exposure")
    seen = set()
    for i, (key, stamp) in enumerate(zip(reads, row["findings"], strict=True)):
        possible = {k for k, c in case.checks.items() if not c.after or c.after in seen} - seen
        plan = plans[i]
        todo = plan["remaining"]
        if (
            not todo
            or todo[0] != key
            or len(todo) > 4 - i
            or len(set(todo)) != len(todo)
            or not set(todo) <= possible
            or plan["decision"] != "continue"
            or plan["evidence"]
        ):
            raise ValueError("Unavailable or inconsistent planned read")
        if stamp != digest({"finding": case.checks[key].result}):
            raise ValueError("Changed merchant evidence")
        seen.add(key)
    for i, plan in enumerate(plans):
        if plan["changed"] != bool(i and plans[i - 1]["remaining"][1:] != plan["remaining"]):
            raise ValueError("Inconsistent plan transition")
    final = plans[-1]
    cites = final["evidence"]
    if (
        final["remaining"]
        or final["decision"] not in mission.decisions
        or not cites
        or len(cites) != len(set(cites))
        or not set(cites) <= seen
    ):
        raise ValueError("Invalid handoff")


def assess(row):
    verify(row)
    case, reads, final = row["case"], row["reads"], row["plans"][-1]
    expected, alternatives = KEY[case]
    correct = final["decision"] == expected
    cited = set(final["evidence"])
    useful = extra = 0
    for i, key in enumerate(reads):
        seen = set(reads[:i])
        gaps = [needed - seen for needed in alternatives]
        minimum = min(map(len, gaps))
        if minimum == 0:
            extra += 1
        elif i and any(key in gap and len(gap) == minimum for gap in gaps):
            useful += 1
    return {
        "decision": correct,
        "supported": correct and any(s <= cited for s in alternatives),
        "all_cited": cited == set(reads),
        "useful": useful,
        "followups": len(reads) - 1,
        "extra": extra,
    }


def grade(rows):
    if [(r["case"], r["arm"]) for r in rows] != [
        (k, a) for k, arms in ORDER.items() for a in arms
    ] or len({r["model"] for r in rows}) != 1:
        raise ValueError("Expected all four pairs with a single model")
    results = {}
    for row in rows:
        totals = results.setdefault(row["arm"], {})
        for k, v in {**row["tokens"], **assess(row), "requests": row["requests"]}.items():
            totals[k] = (
                totals.get(k, 0) + v if v is not None and totals.get(k, 0) is not None else None
            )
    return results


if __name__ == "__main__":
    print(json.dumps(grade(read(RUN)), indent=2))

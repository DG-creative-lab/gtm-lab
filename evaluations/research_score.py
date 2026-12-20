"""Grade the captured trace from saved facts, without tools or merchant traffic."""

import json
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from gtm_lab.plugins.ai_visibility.pilots.research import DECAF, QUESTION, REGULAR, SHARED

from .research_trial import RUN

PUBLIC = Path(__file__).resolve().parents[1] / "frontend/public/research-study.json"
SEALED = "1cae418fcb5fdb29556b274e236195ce5c7a416c4ec4342f88cdea292f299de8"
URLS = {
    "shared_page": SHARED,
    "repeat_shared": SHARED,
    "decaf_page": DECAF,
    "regular_page": REGULAR,
}


def verdict(rows):
    """Independent decision table for observed targets."""
    if any(row["target"] == "unknown" for row in rows.values()):
        return "unknown"
    shared = rows.get("shared_page")
    if not shared:
        return None
    if (
        any(row["offer"] != shared["offer"] for row in rows.values())
        or rows.get("regular_page", {}).get("target", "regular") != "regular"
        or rows.get("repeat_shared", shared)["target"] != shared["target"]
    ):
        return "unstable"
    if "decaf_page" not in rows:
        return None
    return {
        ("decaf", "decaf"): "aligned",
        ("regular", "decaf"): "contrast",
        ("regular", "regular"): "mismatch",
        ("decaf", "regular"): "mismatch",
    }.get((shared["target"], rows["decaf_page"]["target"]))


def adaptation(run):
    """Require the newly introduced or reordered check to actually execute."""
    plans = run["autonomy"]["plans"]
    events = run["events"]
    if (
        not events
        or events[0]["tool"] != "shared_page"
        or events[0]["result"]["target"] != "regular"
    ):
        return []
    if not plans:
        return []
    initial = plans[0]["remaining"][1:]
    executed = [event["tool"] for event in events[1:]]
    return [
        name
        for i, name in enumerate(executed)
        if name not in initial
        or any(
            other in initial and initial.index(other) < initial.index(name)
            for other in executed[i + 1 :]
        )
    ]


def score(run):
    plans = run["autonomy"]["plans"]
    names = [e["tool"] for e in run["events"]]
    rows = {e["tool"]: e["result"] for e in run["events"]}
    n = len(names)
    bounded = (
        run["status"] == "complete"
        and run["origin"] == "model"
        and 0 < n <= 4
        and n == len(rows)
        and len(plans) == len(run["calls"]) == n + 1
    )
    trace = names[:1] == ["shared_page"] and len(plans) == n + 1
    for i, name in enumerate(names):
        row = rows[name]
        at = datetime.fromisoformat(row["at"])
        trace = (
            trace
            and name in URLS
            and row["url"] == URLS[name]
            and at.tzinfo is not None
            and (not i or at >= datetime.fromisoformat(rows[names[i - 1]]["at"]))
            and (
                row["target"] == "unknown"
                or bool(re.fullmatch("[0-9a-f]{64}", row.get("digest", "")))
            )
        )
        if trace:
            remaining = plans[i]["remaining"]
            trace = (
                plans[i]["decision"] == "continue"
                and remaining[:1] == [name]
                and len(remaining) == len(set(remaining)) <= 4 - i
                and set(remaining) <= URLS.keys() - set(names[:i])
                and (i == n - 1 or row["target"] != "unknown")
            )
    pair = [rows.get(t, {}) for t in ("shared_page", "decaf_page")]
    resolved = all(
        r.get("target") in {"regular", "decaf"}
        and r.get("offer", {}).get("sku") == "PODTRIAL-D"
        and r["offer"].get("group") == "6925611401273"
        and r["offer"].get("link") == DECAF
        and r["offer"].get("currency") == "GBP"
        for r in pair
    )
    final = plans[-1] if plans else {}
    cited = final.get("evidence", [])
    expected = verdict(rows)
    supported = (
        bool(expected)
        and not final.get("remaining")
        and expected == final.get("decision") == run.get("report", {}).get("decision")
        and bool(cited)
        and len(set(cited)) == len(cited)
        and set(cited) == rows.keys()
        and verdict({k: rows[k] for k in cited}) == expected
    )
    return {
        "Completed within budget": bounded,
        "Matched plans to dated page reads": trace,
        "Identified both ten-pack targets": resolved,
        "Reproduced the cited decision": supported,
    }


def report(raw):
    if sha256(raw).hexdigest() != SEALED:
        raise ValueError("Unrecognised research trace")
    run = json.loads(raw)
    return {
        "question": QUESTION,
        "requests": len(run["calls"]),
        "checks": score(run),
        "adapted": adaptation(run),
        **{k: run[k] for k in ("model", "events", "autonomy", "report")},
    }


if __name__ == "__main__":
    data = report(RUN.read_bytes())
    PUBLIC.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(data["checks"], data["adapted"])

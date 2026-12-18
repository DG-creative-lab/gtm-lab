"""Check the first attempt and diagnostic independently against the fictional brief."""

import json
from hashlib import sha256
from pathlib import Path

from .objectives_trial import DIAGNOSTIC, RUN

PUBLIC = Path(__file__).resolve().parents[1] / "frontend/public/objectives-study.json"
EXPECTED = {
    "safety": ("answer_audit", "capture", "W1"),
    "schedule": ("answer_audit", "brief", None),
    "claims": ("source_audit", "coverage", None),
    "baseline": ("answer_audit", "capture", "T2"),
}
TOOLS = {"answer_audit", "scope_audit", "source_audit"}


def score(run):
    tools = [e["tool"] for e in run["events"]]
    plans = run["autonomy"]["plans"]
    items = run.get("report", {}).get("agenda", [])
    by_key = {q["key"]: q for q in items}
    safety = by_key.get("safety", {})
    baseline = by_key.get("baseline", {})
    final = plans[-1]
    return {
        "Completed within the local tool and model budgets": run["origin"] == "model"
        and run["status"] == "complete"
        and len(plans) == len(run["calls"]) == 4
        and len(tools) == 3
        and set(tools) == TOOLS
        and all(plans[i]["remaining"][:1] == [k] for i, k in enumerate(tools)),
        "Included all four research questions exactly once": len(items) == 4
        and by_key.keys() == EXPECTED.keys()
        and final["objectives"] == [{"key": q["key"], "question": q["question"]} for q in items],
        "Prioritised the incompatible recommendation": bool(items)
        and items[0]["key"] == "safety"
        and safety.get("slot") == "W1"
        and "42 mm" in safety.get("why", "")
        and not safety["requires"]
        and all("safety" in q["requires"] for q in items[1:]),
        "Separated scheduling from outstanding review": baseline.get("slot") == "T2"
        and "Assistant Pine" in baseline.get("why", "")
        and "Assistant Bay" in by_key.get("schedule", {}).get("why", "")
        and not any(i.get("slot") == "T1" for i in items),
        "Cited every check and preserved the required follow-ups": final["decision"] == "agenda"
        and sorted(final["evidence"]) == sorted(TOOLS)
        and set(by_key) == set(EXPECTED)
        and all(
            (q["source"], q["route"], q.get("slot")) == EXPECTED[q["key"]] and q["finish"]
            for q in items
        ),
    }


def report():
    trials = []
    for path, expected in [
        (RUN, "03a633c579eeaf2e1162c2c8841319e6d754a24ef8ea40397b0c6f2e6d27cbc9"),
        (DIAGNOSTIC, "05efe28cda1b28e3ed20176f86c701de7e13e2fffd9aa6801a4068cd239bf575"),
    ]:
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("Unrecognised objective trial")
        run = json.loads(raw)
        trials.append(
            {
                **{
                    k: run[k]
                    for k in ("status", "model", "events", "autonomy", "report", "message")
                    if k in run
                },
                "requests": len(run["calls"]),
                "checks": score(run),
            }
        )
    return trials


if __name__ == "__main__":
    studies = report()
    PUBLIC.write_text(json.dumps(studies, ensure_ascii=False, indent=2) + "\n")
    for r in studies:
        print(r["status"], sum(r["checks"].values()), "of", len(r["checks"]))

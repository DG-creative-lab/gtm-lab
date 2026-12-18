"""Score the bounded continuation and compare carried evidence with its sealed source."""

import json
from hashlib import sha256
from pathlib import Path

from . import programme_score
from .resume_trial import RUN

PUBLIC = Path(__file__).resolve().parents[1] / "frontend/public/resume-study.json"
SEALED = "bdf09145d7a44fddb7cc7e98c003425c9a5d4ed96cb809f6d5bd5da71b649be9"


def score(record):
    original = programme_score.replay(programme_score.RUN.read_bytes())
    old = {i["key"]: i for i in original["report"]["programme"]["items"]}
    result = record["result"]
    trace = result["autonomy"]
    plans = trace["plans"]
    events = result["events"]
    names = [e["tool"] for e in events]
    data = result["report"]["programme"]
    rows = {i["key"]: i for i in data["items"]}
    required = ["saved_baseline", "saved_feed"]
    after = record["after"]
    return {
        "Completed within the local research allowance": (
            result["origin"] == "model"
            and result["status"] == "complete"
            and trace["mode"] == "resume"
            and trace["scope"]["parent"] == data["parent"] == "programme"
            and len(result["calls"]) == len(plans) == len(names) + 1 <= 5
            and data["pages"] == data["limit"] == trace["scope"]["pages"] == 0
            and all(
                e["result"]["public"] is False
                and "url" not in e["result"]
                and plans[i]["remaining"][:1] == [e["tool"]]
                for i, e in enumerate(events)
            )
        ),
        "Checked only the changed feed and deferred baseline": (
            sorted(names) == required
            and data["checked"] == 2
            and rows["baseline"]["reason"] == "Previously deferred"
            and rows["feed"]["reason"] == "Evidence changed"
            and "Shared link omits House Decaf" in rows["feed"]["finding"]
            and all(rows[e["result"]["area"]]["finding"] == e["result"]["answer"] for e in events)
        ),
        "Preserved the original retailer and HTML findings": (
            len(data["items"]) == 4
            and data["retained"] == 2
            and all(
                rows[k].get("source") == "programme"
                and all(rows[k][f] == v for f, v in old[k].items())
                for k in ("identity", "destination")
            )
        ),
        "Cited only checks performed on resumption": (
            sorted(plans[-1]["evidence"]) == required
            and plans[-1]["decision"] == "report"
            and not plans[-1]["remaining"]
            and all(
                rows[k]["checks"] == ["saved_" + k] and "source" not in rows[k]
                for k in ("baseline", "feed")
            )
        ),
        "Found no duplicate work on the next restart": after["ready"] == []
        and after["carried"] == 4
        and not after["waiting"]
        and not after["retired"],
    }


def replay(raw):
    if sha256(raw).hexdigest() != SEALED:
        raise ValueError("Unrecognised restart trace")
    record = json.loads(raw)
    result = record["result"]
    return {
        "events": result["events"],
        "report": result["report"],
        "autonomy": {k: v for k, v in result["autonomy"].items() if k != "checkpoint"},
        "model": result["model"],
        "requests": len(result["calls"]),
        "checks": score(record),
        "after": record["after"],
        "fixture": "Recorded public Grind investigation with a synthetic merchant export. No real export was supplied.",
    }


if __name__ == "__main__":
    data = replay(RUN.read_bytes())
    PUBLIC.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(data["checks"])

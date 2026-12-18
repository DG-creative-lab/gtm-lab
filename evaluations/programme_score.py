"""Independent replay of the recorded Grind programme. Never invoke a research reader."""

import json
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from .programme_trial import RUN

PUBLIC = Path(__file__).resolve().parents[1] / "frontend/public/programme-study.json"
SEALED = "5925b22959ece9291cdd6489bb24d5b71d5f6515d89c3bd9c622fd42240a3909"
SHARED = "https://grind.co.uk/products/taster-pack-pods"
URLS = {
    "shared_page": SHARED,
    "decaf_page": SHARED + "?variant=40922412449849",
    "check_ocado": "https://www.ocado.com/products/grind-pod-refills-decaf-blend/591679011",
}


def score(run):
    trace = run["autonomy"]
    plans = trace["plans"]
    events = run["events"]
    names = [e["tool"] for e in events]
    observed = {e["tool"]: e["result"] for e in events}
    report = run.get("report", {}).get("programme", {})
    items = report.get("items", [])
    rows = {i["key"]: i for i in items}
    n = len(names)
    pages = 0
    timed = True
    last = None
    for e in events:
        row = e["result"]
        if row["public"]:
            pages += 1
            at = datetime.fromisoformat(row["at"])
            timed = (
                timed
                and at.tzinfo is not None
                and (last is None or at >= last)
                and row["url"] == URLS.get(e["tool"])
            )
            last = at
        elif "url" in row or e["tool"] in URLS:
            timed = False
        if row["remaining_pages"] != 4 - pages:
            timed = False
    bounded = (
        run["status"] == "complete"
        and run["origin"] == "model"
        and len(run["calls"]) == len(plans) == n + 1 <= 5
        and 0 < n == len(observed)
        and trace["scope"]["pages"] == report["limit"] == 4
        and timed
        and pages == report["pages"] <= 4
        and all(
            plans[i]["remaining"][:1] == [name] and plans[i]["decision"] == "continue"
            for i, name in enumerate(names)
        )
    )
    target = observed.get("check_ocado", {})
    shared = observed.get("shared_page", {})
    decaf = observed.get("decaf_page", {})
    # This replay tests the observed blocked listing and documented two-URL contrast.
    focused = (
        target.get("state") == "blocked"
        and rows.get("identity", {}).get("status") == "Open"
        and shared.get("area") == "destination"
        and target.get("area") == "identity"
        and target.get("url") == URLS["check_ocado"]
    )
    pair = bool(
        shared.get("target") == "regular"
        and decaf.get("target") == "decaf"
        and names.index("shared_page") < names.index("decaf_page")
        and all(
            row.get("url") == URLS[key]
            and row.get("offer", {}).get("sku") == "PODTRIAL-D"
            and re.fullmatch("[0-9a-f]{64}", row.get("digest", ""))
            for key, row in (("shared_page", shared), ("decaf_page", decaf))
        )
    )
    feed = rows.get("feed", {})
    adapted = bool(
        focused
        and not any(k.startswith("check_") for k in names[names.index("check_ocado") + 1 :])
        and "shared_page" in feed.get("checks", [])
        and "regular House" in feed.get("action", "")
        and "saved_feed" in names
        and "saved_feed" not in plans[0]["remaining"]
        and names.index("saved_feed") > names.index("shared_page")
    )
    cited = bool(
        len(items) == 4
        and rows.keys() == {"identity", "destination", "baseline", "feed"}
        and rows["baseline"]["status"] == "Deferred"
        and not rows["baseline"]["checks"]
        and report["checked"] == len({e["result"]["area"] for e in events}) == 3
        and plans[-1]["decision"] == "report"
        and not plans[-1]["remaining"]
        and sorted(plans[-1]["evidence"]) == sorted(names)
        and all(
            set(i["checks"])
            == {
                name
                for name, r in observed.items()
                if r["area"] == i["key"] or (name == "shared_page" and i["key"] == "feed")
            }
            for i in items
        )
    )
    return {
        "Kept one shared budget": bounded,
        "Kept Ocado’s identity unresolved": focused,
        "Verified the HTML comparison in order": pair,
        "Carried the shared link finding into the feed review": adapted,
        "Accounted for every objective and check": cited,
    }


def replay(raw):
    if sha256(raw).hexdigest() != SEALED:
        raise ValueError("Unrecognised programme trace")
    run = json.loads(raw)
    return {
        **{k: run[k] for k in ("events", "report", "autonomy", "model")},
        "checks": score(run),
        "requests": len(run["calls"]),
    }


if __name__ == "__main__":
    data = replay(RUN.read_bytes())
    PUBLIC.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(data["checks"])

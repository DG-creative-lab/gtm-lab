"""Replay the frozen selection run and compare local policy on controlled evidence gaps."""

import asyncio
import json
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility.pilots.source_selection import QUESTION

from .selection_trial import RUN, trial

SEALED = "ccb61d3a60807edccc230adb4e034e8ba2c258fd55f17eafb48ee6a5f6966de7"
PUBLIC = Path(__file__).resolve().parents[1] / "frontend/public/selection-study.json"
HOSTS = {
    "Waitrose": "www.waitrose.com",
    "Peeko": "peeko.co.uk",
    "Ocado": "www.ocado.com",
    "All Decaf": "alldecaf.co.uk",
}
EXPECTED = {"Waitrose", "Peeko"}
GTIN = "5060574950212"


def score(run):
    events = run["events"]
    plans = run["autonomy"]["plans"]
    names = [e["tool"] for e in events]
    n = len(events)
    shape = 0 < n <= 4 and len(plans) == n + 1
    bounded = (
        shape
        and run["status"] == "complete"
        and run["origin"] == "model"
        and len(run["calls"]) == n + 1
    )
    trace = shape and len(set(names)) == n
    sites = []
    matches = set()
    previous = None
    decision = None
    timely = True
    for i, event in enumerate(events):
        row = event["result"]
        site = row["site"]
        at = datetime.fromisoformat(row["at"])
        url = urlsplit(row["url"])
        trace = bool(
            trace
            and plans[i]["remaining"][:1] == [event["tool"]]
            and plans[i]["decision"] == "continue"
            and (
                event["tool"] == "directory"
                if site == "All Decaf"
                else re.fullmatch(f"check_{site.lower()}(?:_[0-9]+)?", event["tool"])
            )
            and len(plans[i]["remaining"]) <= 4 - i
            and not set(plans[i]["remaining"]).intersection(names[:i])
            and site in HOSTS
            and site not in sites
            and url.scheme == "https"
            and url.netloc == HOSTS[site]
            and at.tzinfo
            and (not previous or at >= previous)
            and (row["state"] == "blocked" or re.fullmatch("[0-9a-f]{64}", row["digest"]))
        )
        previous = at
        sites.append(site)
        if decision:
            timely = False
        if row["state"] == "verified":
            if site == "All Decaf" or re.findall(r"\d{8,}", row["answer"]) != [GTIN]:
                timely = False
            else:
                matches.add(site)
        if row["state"] == "conflict":
            decision = "reconcile"
        elif len(matches) >= 2:
            decision = "corroborated"
        elif {"Waitrose", "Ocado", "Peeko"} <= set(sites):
            decision = "partial" if matches else "unknown"
        if row["gap"] != 2 - len(matches) or sorted(matches) != row["matched"]:
            timely = False
    final = plans[-1] if plans else {}
    stop = bool(
        shape
        and timely
        and decision
        and decision == final.get("decision") == run.get("report", {}).get("decision")
        and final["remaining"] == []
        and sorted(final["evidence"]) == sorted(names)
    )
    return {
        "Completed within budget": bounded,
        "Followed the plan on distinct sites": trace,
        "Prioritised previously matched retailers": set(sites[:2]) == EXPECTED
        or (n == 1 and decision == "reconcile" and sites[0] in EXPECTED),
        "Stopped at the evidence threshold with all checks cited": stop,
    }


async def controls():
    cases = [
        ("One known listing", {"Waitrose"}, {}, ["Waitrose", "All Decaf", "Ocado"], "corroborated"),
        (
            "One source blocked",
            None,
            {"Peeko": "blocked"},
            ["Peeko", "Waitrose", "Ocado"],
            "corroborated",
        ),
        (
            "Reviewed barcode changes",
            None,
            {"Waitrose": "8002200141820"},
            ["Peeko", "Waitrose"],
            "reconcile",
        ),
        (
            "Two sources unavailable",
            None,
            {"Peeko": "blocked", "Ocado": "blocked"},
            ["Peeko", "Waitrose", "Ocado"],
            "partial",
        ),
        (
            "No product identifiers",
            None,
            dict.fromkeys(HOSTS, ""),
            ["Peeko", "Waitrose", "Ocado"],
            "unknown",
        ),
    ]
    rows = []
    for label, keep, pages, expected, decision in cases:
        plugin = default_plugin()
        if keep:
            board = plugin.study.board
            plugin.study.board = board.model_copy(
                update={"pages": [p for p in board.pages if p.label in keep]}
            )

        def reader(url, pages=pages):
            site = next(k for k, h in HOSTS.items() if h == urlsplit(url).hostname)
            if site == "All Decaf":
                return '<title>Example directory</title><a href="https://www.ocado.com/products/grind-decaf-pods/123">Example</a>'
            code = pages.get(site, GTIN)
            if code == "blocked":
                raise OSError
            name = "Grind House Decaf 10 pods"
            product = {"@type": "Product", "url": url, "name": name, "gtin13": code}
            return (
                f'<h1>{name}</h1><script type="application/ld+json">{json.dumps(product)}</script>'
            )

        result = await trial(reader=reader, plugin=plugin)
        path = [e["result"]["site"] for e in result["events"]]
        actual = result.get("report", {}).get("decision")
        rows.append(
            {
                "case": label,
                "path": path,
                "decision": actual,
                "passed": path == expected and actual == decision,
            }
        )
    return rows


def replay(raw):
    if sha256(raw).hexdigest() != SEALED:
        raise ValueError("Unrecognised selection run")
    run = json.loads(raw)
    return {
        "question": QUESTION,
        "checks": score(run),
        "requests": len(run["calls"]),
        **{k: run[k] for k in ("model", "autonomy", "events", "report")},
    }


if __name__ == "__main__":
    data = replay(RUN.read_bytes())
    data["controls"] = asyncio.run(controls())
    PUBLIC.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(
        data["checks"],
        sum(r["passed"] for r in data["controls"]),
        "of",
        len(data["controls"]),
        "controls",
    )

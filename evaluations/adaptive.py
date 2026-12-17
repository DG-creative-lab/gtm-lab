"""Audit the adaptive trace and compare its observed outcomes to the fixed same-brief run."""

from gtm_lab.plugins.ai_visibility.retail.adaptive import CARD_LIMIT, estimate
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, admit


def validate(run):
    if run["skill"] != "dd5ea3b848af4cf9d2c272a1f7b5ca88399df15fdaf33ae372417fd0442099d0":
        raise ValueError("Unexpected adaptive instructions")
    seen = set()
    offered = {}
    for event in run["searches"]:
        ids = set(event["ids"])
        if len(ids) != len(event["ids"]) or len(ids) > CARD_LIMIT:
            raise ValueError("Card budget or uniqueness failure")
        if event.get("error"):
            if ids or event.get("candidates"):
                raise ValueError("Failed reads cannot supply evidence")
            continue
        query = event["query"]
        if query.startswith("route-"):
            route = offered.get(query)
            target = (
                event["term"]
                if event["source"] == "/search"
                else event["source"].removeprefix("/collections/")
            )
            if route != {"source": target, "page": event["page"]}:
                raise ValueError("Route was not offered")
        elif (
            event["source"] != "/search"
            or event["term"] != query.strip().casefold()
            or event["page"] != 1
        ):
            raise ValueError("Invalid initial search")
        pool = set(event["candidates"])
        if (
            not pool <= ids
            or event["added"] != len(ids - seen)
            or event["overlap"] != len(ids & seen)
            or event["new_candidates"] != len(pool - seen)
            or event["withheld"] < 0
            or not event.get("digest")
        ):
            raise ValueError("Inconsistent page counts")
        offered = event["routes"]
        seen.update(ids)
    checks = admit(Brief.model_validate(run["brief"]), run["pages"], run["pages"])
    if estimate(run["searches"], run["pages"], checks) != run["coverage"]:
        raise ValueError("Coverage does not follow from the recorded sample")


def compare(baseline, study, original, current):
    if study.get("strategy") != "adaptive" or any(
        study[k] != baseline[k] for k in ("model", "policy", "brief", "mode")
    ):
        raise ValueError("Unmatched discovery runs")
    eligible = {r["id"] for r in current["rows"] if not r["exclude"]}
    previous = {r["id"] for r in original["rows"] if r["admitted"]}
    now = {r["id"] for r in current["rows"] if r["admitted"]}

    def costs(run, scored):
        m = scored["metrics"]
        return {
            "requests": len(run["calls"]),
            "reads": len(run["searches"]),
            "cards": sum(len(e["ids"]) for e in run["searches"]),
            "distinct": m["found"]["total"],
            "inspected": len(run["pages"]),
            "accepted": m["admitted"]["hits"],
            "precision": m["admitted"]["precision"],
            "recall": m["admitted"]["recall"],
            "seconds": run["seconds"],
            "tokens": scored["usage"],
        }

    events = study["searches"]
    rows = []
    seen = set()
    for e in events:
        fresh = set(e["ids"]) - seen
        source = e["term"] or e["source"].split("/")[-1].replace("-", " ")
        rows.append(
            {
                "source": source,
                "page": e["page"],
                "added": len(fresh),
                "overlap": e["overlap"],
                "candidates": e["new_candidates"],
                "matches": len(fresh & eligible),
                "withheld": e["withheld"],
            }
        )
        seen.update(fresh)
    # Retrospective retrieval only. Never reuse the baseline agent's decisions.
    prefix = {sku for e in events[:2] for sku in e["ids"]}
    swaps = [
        {"term": e["query"], "hits": len((prefix | set(e["ids"])) & eligible)}
        for e in baseline["searches"]
        if not any(e["query"] == a["term"] for a in events[:2])
    ]
    return {
        "previous": costs(baseline, original),
        "current": costs(study, current),
        "coverage": study["coverage"],
        "eligible": len(eligible),
        "steps": rows,
        "swaps": swaps,
        "remaining": len(events[-1]["routes"]),
        "rows": [
            {
                "name": r["name"],
                "url": r.get("offer", r["url"]),
                "before": r["id"] in previous,
                "after": r["id"] in now,
                "seen": r["found"],
            }
            for r in current["rows"]
            if not r["exclude"]
        ],
    }

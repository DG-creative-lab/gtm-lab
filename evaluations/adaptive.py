"""Audit the adaptive trace and compare its observed outcomes to the fixed same-brief run."""

from gtm_lab.plugins.ai_visibility.retail import selection
from gtm_lab.plugins.ai_visibility.retail.adaptive import CARD_LIMIT, estimate
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, admit


def validate(run):
    selected = run.get("strategy") == "selector-v1"
    brief = Brief.model_validate(run["brief"])
    expected = (
        "e71adb8fe0f3330a36f2a06675e7a3d7337ed8b679b13530f785fbc3702d98fb"
        if selected
        else "dd5ea3b848af4cf9d2c272a1f7b5ca88399df15fdaf33ae372417fd0442099d0"
    )
    if run["skill"] != expected:
        raise ValueError("Unexpected adaptive instructions")
    seen = set()
    offered = {}
    events = run["searches"]
    for i, event in enumerate(events):
        if selected:
            move = selection.choose(brief, events[:i])
            if move.action == "stop" or (
                event.get("action"),
                event["query"],
                event.get("reason"),
            ) != (move.action, move.query, move.reason):
                raise ValueError("Route differs from selector decision")
        ids = set(event["ids"])
        if len(ids) != len(event["ids"]) or len(ids) > CARD_LIMIT:
            raise ValueError("Card budget or uniqueness failure")
        if event.get("error"):
            if ids or event.get("candidates"):
                raise ValueError("Failed reads cannot supply evidence")
            continue
        query = event["query"]
        if selected and event["action"] == "continue":
            prev = events[i - 1]
            if (
                any(
                    event.get(k) != prev.get(k)
                    for k in ("source", "term", "page", "digest", "routes")
                )
                or event.get("offset") != prev.get("offset", 0) + len(prev["ids"])
                or len(ids) != min(CARD_LIMIT, prev["withheld"])
                or event["withheld"] != prev["withheld"] - len(ids)
                or any(
                    ids.intersection(earlier["ids"])
                    for earlier in events[:i]
                    if earlier.get("digest") == event.get("digest")
                )
            ):
                raise ValueError("Invalid continuation")
        elif query.startswith("route-"):
            route = offered.get(query)
            target = (
                event["term"]
                if event["source"] == "/search"
                else event["source"].removeprefix("/collections/")
            )
            kind = "search" if event["source"] == "/search" else "collection"
            if (
                not route
                or route.get("kind", kind) != kind
                or route["source"] != target
                or route["page"] != event["page"]
            ):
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
    checks = admit(brief, run["pages"], run["pages"], policy=run["policy"])
    coverage = estimate(events, run["pages"], checks)
    if selected:
        coverage["withheld"] = selection.sample(events)
    if coverage != run["coverage"]:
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

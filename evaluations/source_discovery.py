"""Audit the saved Grind study offline. Keep stopped, recovery and post-run checks distinct."""

import json
from hashlib import sha256

from evaluations.blind_score import ROOT, frozen
from gtm_lab.plugins.ai_visibility.retail import public_product as public
from gtm_lab.plugins.ai_visibility.retail import source_discovery as discovery

DIGESTS = {
    "stopped": "553e915f46600c964b23ed87bab63faaf99be239a1932e9e7acbcbd1ebd415c1",
    "run": "5e23fdaaf7bc5d01b96c1893a79776c0dff2c351fa028043b710b706b4b49c65",
    "diagnostic": "9d4bf35b74746ae2b1c9ea7ca46d60ddc5c7a04815fbc5d5073d051e5e189b94",
    "microdata": "22231e0999da20813768cca3674420346b76ca5cd0660a50ecfb2e1025446e40",
}
DEST = ROOT / "frontend/public/source-discovery.json"


def records():
    return {
        key: frozen(ROOT / f"evaluations/source_{key}.json", digest)
        for key, digest in DIGESTS.items()
    }


def describe(page, targets):
    url = page["url"]
    return {
        "url": url,
        "host": public.host(url),
        "brandHint": public.brand_hint(url, targets),
        "read": bool(page.get("digest")),
        "title": page.get("name") or page.get("heading", "").split(" | ")[0][:90],
        "issues": page["issues"],
        "mentions": page.get("mentions", []),
        "matched": page.get("gtin") in targets,
    }


def score(stopped, run, diagnostic, microdata):
    _, targets = discovery.catalogue()
    if (
        stopped["status"] != "incomplete"
        or stopped["pages"]
        or len(stopped["rounds"]) != 1
        or stopped["parent"] != discovery.PARENT
        or run["parent"] != discovery.PARENT
        or run["status"] != "complete"
        or run["mode"] != "search-bridge"
        or run["skill"] != sha256(discovery.SKILL.read_bytes()).hexdigest()
    ):
        raise ValueError("Different experiment")
    original = stopped["rounds"][0]["searches"]
    rounds = run["rounds"]
    if (
        len(original) != 3
        or len(rounds) != 3
        or [r["planner"] for r in rounds] != ["carried", "model", "model"]
        or rounds[0]["query"] not in {q for event in original for q in event["queries"]}
    ):
        raise ValueError("Unexpected search allocation")
    prior = []
    steps = []
    for task, event in zip(discovery.PASSES, rounds, strict=True):
        leads = event["leads"]
        chosen = discovery.choose(leads, prior, task, targets, replay=True)
        pages = run["pages"][len(prior) : len(prior) + len(chosen)]
        if (
            event["task"] != task
            or "error" in event
            or not event["query"]
            or discovery.candidates(leads) != leads
            or event["chosen"] != chosen
            or [p["url"] for p in pages] != chosen
        ):
            raise ValueError("Reads must follow the recorded search policy")
        steps.append(
            {
                "query": event["query"],
                "leads": len(leads),
                "rows": [describe(p, targets) for p in pages],
            }
        )
        prior.extend(pages)
    report = discovery.report(prior, targets)
    if prior != run["pages"] or report != run["report"]:
        raise ValueError("Inconsistent study totals")
    if discovery.reserve(rounds, prior, targets) != [p["url"] for p in diagnostic]:
        raise ValueError("Unexpected extra read")
    if not any(
        p.get("digest") and p["url"] == microdata["url"] and p["digest"] == microdata["digest"]
        for p in diagnostic
    ):
        raise ValueError("Re-extraction requires the same page")
    return {
        "date": run["started"][:10],
        "calls": len(stopped["rounds"]) + sum(r["planner"] == "model" for r in rounds),
        "hosted": len(original),
        "bridge": len(rounds),
        "steps": steps,
        "report": report,
        "baseline": 15 - len(targets),
        "sample": 15,
        "extra": [describe(p, targets) for p in diagnostic],
        "replay": {
            **describe(microdata, targets),
            "gtin": microdata["gtin"],
            "packs": microdata["packs"],
            "pence": microdata["pence"],
        },
    }


if __name__ == "__main__":
    result = score(**records())
    DEST.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(result["report"])

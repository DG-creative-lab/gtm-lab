"""Two counterbalanced pairs of first-page searches with one changed sentence."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from . import ucp
from .competitors import observations
from .feedback import reconcile
from .identity import listings
from .query_plans import CUE

REFERENCE = Path(__file__).resolve().parents[3] / "data/examples/grind-discoverability.json"
ORDER = ("original", "composting", "composting", "original")
# Short labels for reviewed IDs. Never forward free-form remote titles to a model.
LABELS = {
    "6972858925113": "30 pods · Decaf",
    "4807729741881": "30 pods",
    "6972863414329": "100 pods · Decaf",
    "2475311005753": "100 pods",
    "7017951035449": "60 pods",
    ucp.GROUP: "10 Pod Box",
    "7085382008889": "Black Tin",
    "15981409403253": "Chocolate Orange",
    "7283355975737": "Complete Collection",
    "14832823566709": "Grind × Baileys",
    "1604443668537": "Pink Tin",
    "6953213198393": "Silver Tin",
}
LIMITS = (
    "The position belongs to a product group in Grind’s first page. House Decaf is a variant inside it. "
    "Quick repeats can share cached results. ChatGPT recommendations are separate observations. "
    "These checks cannot establish whether ChatGPT used UCP or why its answer changed."
)


def product_id(item):
    match = re.fullmatch(r"gid://shopify/Product/([1-9][0-9]{0,23})", str(item.get("id", "")))
    if not match:
        raise ValueError("Invalid product identifier")
    return match[1]


def measure(step, at, payload):
    result = ucp.extract("search", payload)
    content = ucp.content(payload)
    ids = [product_id(item) for item in content["products"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Repeated product in one search page")
    if result["status"] not in {
        "Returned",
        "Group outside this page",
        "Decaf outside returned variants",
    }:
        raise ValueError("Unresolved product identity")
    more = None
    if "pagination" in content:
        more = ucp.record(content["pagination"]).get("has_next_page")
        if type(more) is not bool:
            raise ValueError("Unconfirmed page boundary")
    return {
        "arm": step,
        "at": at,
        "ids": ids,
        "response": ucp.digest(payload),
        "position": result.get("position"),
        "more": more,
        "variants": result.get("variants"),
        "sku": result.get("sku"),
        "price": result.get("price"),
        "stock": result.get("stock"),
        "status": result["status"],
    }


def run_searches(order, queries, measure_trial, failure):
    """Keep complete runs together. No retries, previous-run substitutions or user text."""
    try:
        profile = ucp.fetch("profile")
        if "dev.ucp.shopping.catalog.search" not in ucp.capabilities(profile):
            raise ValueError("Unsupported profile")
        listing = ucp.fetch("list")
        if "search_catalog" not in ucp.tools(listing):
            raise ValueError("No public search")
        trials = []
        for step in order:
            at = datetime.now(UTC).isoformat()
            trials.append(measure_trial(step, at, ucp.fetch(step)))
    except ucp.FAILURES as exc:
        raise ValueError(failure) from exc
    return {
        "origin": "Project run",
        "profile": ucp.PROFILE,
        "agent": ucp.AGENT,
        "version": ucp.VERSION,
        "country": "GB",
        "queries": queries,
        "tool": "search_catalog",
        "profile_digest": ucp.digest(profile),
        "tools_digest": ucp.digest(listing),
        "trials": trials,
    }


def scan():
    return run_searches(
        ORDER,
        ucp.SEARCHES,
        measure,
        "Could not verify all four searches. Previous experiment retained.",
    )


def compare(a, b):
    """Never assign a synthetic rank to a missing product or a missing variant."""
    left, right = a["ids"], b["ids"]
    delta = None
    passed = []
    if a["position"] and b["position"]:
        delta = b["position"] - a["position"]
        passed = [i for i in right[: b["position"] - 1] if i in left[a["position"] :]]
    return {
        "original": a,
        "composting": b,
        "change": delta,
        "overlap": len(set(left) & set(right)),
        "passed": passed,
    }


def finding(pairs):
    a, b = pairs
    if any(p["change"] is None for p in pairs):
        return "The 10 Pod Box was missing from at least one first page. Compare presence separately from position."
    if any(a[k]["position"] != b[k]["position"] for k in ucp.SEARCHES):
        return "The ten-pack’s position varied between repeats. Inspect both pairs before interpreting the difference."
    change = a["change"]
    start = a["original"]["position"]
    end = a["composting"]["position"]
    if not change:
        return f"The 10 Pod Box stayed at #{start} in all four searches."
    direction = "lower" if change > 0 else "higher"
    unit = "place" if abs(change) == 1 else "places"
    return f"With the composting preference, the 10 Pod Box moved {abs(change)} {unit} {direction} in both pairs, from #{start} to #{end}."


def answers(study, entries, queries, reviewed=None):
    if reviewed is None:
        reviewed = observations(
            study, entries, reconcile(study, entries, study.board), listings(study.board)
        )
    prompts = {entry["slot"]: entry.get("prompt") for entry in entries}
    result = {}
    for key, text in queries.items():
        matches = [
            r
            for r in reviewed
            if r["surface"] == "ChatGPT Search"
            and r["track"] == "Exploratory"
            and prompts.get(r["slot"]) == text
        ]
        if len(matches) == 1:
            r = matches[0]
            result[key] = {k: r[k] for k in ("date", "task", "slot", "grind", "torrie")}
    return result


def overview(study, entries, reviewed=None):
    if not study.merchant:
        return None
    run = study.merchant.get("experiment") or json.loads(REFERENCE.read_text())
    trials = run["trials"]
    pairs = [compare(trials[0], trials[1]), compare(trials[3], trials[2])]
    answer = answers(study, entries, run["queries"], reviewed)
    skus = sum(bool(r["sku"]) for r in trials)
    summary = finding(pairs)
    evidence = f"House Decaf (PODTRIAL-D) appeared in {skus} of 4 responses."
    if skus == 4:
        if (
            all(r["price"] and r["stock"] == "in_stock" for r in trials)
            and len({r["price"] for r in trials}) == 1
        ):
            evidence += f" All four listed it at £{trials[0]['price']} and in stock."
        elif len({(r["price"], r["stock"]) for r in trials}) > 1:
            evidence += (
                " Price or stock signals varied. Check the offer before drawing conclusions."
            )
    ids = {i for r in trials for i in r["ids"]}
    return {
        **{k: v for k, v in run.items() if k != "trials"},
        "pairs": pairs,
        "answers": answer,
        "labels": {i: LABELS.get(i, "Product " + i) for i in sorted(ids)},
        "target": ucp.GROUP,
        "summary": summary,
        "evidence": evidence,
        "limits": LIMITS,
        "identical": all(
            pairs[0][key]["response"] == pairs[1][key]["response"] for key in run["queries"]
        ),
    }


def report(study, entries):
    data = overview(study, entries)
    title = "Catalogue discoverability"
    if not data:
        return {"title": title, "answer": "Select a UK Grind decaf pod project."}
    date = data["pairs"][0]["original"]["at"][:10]
    parts = [
        f"{date} · Grind UCP · GB · First page. Added “{CUE}”",
        data["summary"],
        data["evidence"],
    ]
    if data["identical"]:
        parts.append("Each question returned the same response hash on repeat.")
    if any(pair[arm]["more"] is None for pair in data["pairs"] for arm in ucp.SEARCHES):
        parts.append("Next-page availability is unknown for responses without pagination.")
    for index, pair in enumerate(data["pairs"], 1):
        if pair["passed"]:
            names = ", ".join(data["labels"][item] for item in pair["passed"])
            parts.append(f"Pair {index} · Moved ahead of the ten-pack · {names}.")
    for key, label in (("original", "Original"), ("composting", "Composting")):
        r = data["answers"].get(key)
        parts.append(
            f"{label} · ChatGPT Search · "
            + (
                f"{r['date']} · Grind {r['grind']} · Torrié {r['torrie']}"
                if r
                else "No matching reviewed answer in this project."
            )
        )
    parts.append(LIMITS)
    return {"title": title, "answer": "\n".join(parts), "experiment": data}

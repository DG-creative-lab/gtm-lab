"""Separate shopper evidence, reviewer judgement, proposed searches and real retrieval."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from gtm_lab.contracts import Value

from . import discoverability, ucp
from .query_plans import ORDER, PLANS, QUERIES, SEARCHES, SIGNALS, TASK

REFERENCE = Path(__file__).resolve().parents[3] / "data/examples/grind-intent.json"
LIMITS = (
    "One first page per query. Positions belong to the 10 Pod Box group. "
    "These are proposed rewrites tested on Grind UCP. ChatGPT’s actual searches and the shopper’s purchase plans remain unknown."
)
ACTIONS = {
    "compare": "Compare eligible ten-packs and their prices. Verify the exact blend and one-off purchase terms before linking.",
    "fit": "Check Nespresso Original compatibility, ten-pack size and House Decaf selection before comparing offers.",
    "unclear": "Ask whether to compare options or first check a specific product. Hold the recommendation.",
}
LABELS = {"compare": "Compare options", "fit": "Check product fit", "unclear": "Unclear"}


class Review(Value):
    arm: Literal["original", "composting"]
    task: Literal["compare", "fit", "unclear"]


def record_review(state, review):
    if review is None:
        raise ValueError("Choose a shopper question and a task.")
    current = state.get("intent_reviews", {})
    return {
        **current,
        review.arm: {
            "task": review.task,
            "at": datetime.now(UTC).isoformat(),
            "source": ucp.digest(SEARCHES[review.arm]),
        },
    }


def interpret(prompt, review=None):
    """Exact controlled scenarios only. No labels from retrieval or later outcomes."""
    arm = next((key for key, source in SEARCHES.items() if source == prompt), None)
    if not arm:
        return {"task": "unclear", "signals": [], "action": ACTIONS["unclear"]}
    signals = [
        {"key": key, "label": label, "quote": quote}
        for key, (label, quote) in SIGNALS.items()
        if quote in prompt
    ]
    if review and review["source"] != ucp.digest(prompt):
        review = None
    proposed = "compare" if TASK in prompt else "unclear"
    task = review["task"] if review else proposed
    action = ACTIONS[task]
    if arm == "composting" and task != "unclear":
        action += (
            " Prefer home-compostable options. Ask if this is essential before excluding others."
        )
    return {
        "prompt": prompt,
        "signals": signals,
        "suggestion": {"compare": "category", "fit": "fit", "unclear": None}[task],
        "proposed": proposed,
        "task": task,
        "reviewed": review["at"] if review else None,
        "reason": TASK,
        "alternative": "Checking whether a small trial pack fits the machine is also plausible.",
        "unknown": "Previous purchases, decision maker and purchase deadline are unknown.",
        "action": action,
    }


def measure(step, at, payload):
    row = discoverability.measure(step, at, payload)
    details = ucp.extract("search", payload)
    return {
        **row,
        "plan": details.get("plan", "Unknown"),
        "original_claim": details.get("original", False),
        "compost_claim": details.get("home_compostable", False),
        "variant_url": details.get("has_variant_url", False),
    }


def scan():
    return discoverability.run_searches(
        ORDER, QUERIES, measure, "Could not verify every rewrite. Previous results retained."
    )


def checks(row, arm):
    if not row["sku"]:
        return [row["status"]]
    issues = []
    if not row["price"]:
        issues.append("Price unknown")
    elif Decimal(row["price"]) >= 6:
        issues.append("At or above £6")
    if row["stock"] != "in_stock":
        issues.append("Out of stock" if row["stock"] == "out_of_stock" else "Stock unknown")
    if row["plan"] != "Not required":
        issues.append(
            "Subscription required" if row["plan"] == "Required" else "One-off purchase unconfirmed"
        )
    if not row["original_claim"]:
        issues.append("Check Original compatibility")
    if arm == "composting" and not row["compost_claim"]:
        issues.append("Check home composting claim")
    if not row["variant_url"]:
        issues.append("No variant URL returned")
    return issues


def summarise(pairs):
    full, category = pairs[0], pairs[1]

    def movement(pair):
        change = pair["change"]
        if change is None:
            return "missing from at least one page"
        a, b = pair["original"]["position"], pair["composting"]["position"]
        return f"#{a} → #{b}"

    lines = [
        f"With home composting added, the full question gave {movement(full)} and “decaf coffee pods” gave {movement(category)}."
    ]
    if (full["change"] or 0) * (category["change"] or 0) < 0:
        lines.append("The direction reversed when we shortened the question.")
    broad = pairs[-1]
    if all(broad[arm]["position"] == 1 for arm in SEARCHES):
        lines.append(
            "Both searches without decaf placed the group first, but lost the requested blend."
        )
    return " ".join(lines)


def overview(study):
    if not study.merchant:
        return None
    run = study.merchant.get("intent") or json.loads(REFERENCE.read_text())
    if run["queries"] != QUERIES or [r["arm"] for r in run["trials"]] != list(ORDER):
        # Keep the project usable after a protocol change without relabelling its old results.
        run = json.loads(REFERENCE.read_text())
        run["origin"] = "Public reference · Saved project used a different plan"
    readings = {
        key: interpret(prompt, study.merchant.get("intent_reviews", {}).get(key))
        for key, prompt in SEARCHES.items()
    }
    trials = {row["arm"]: row for row in run["trials"]}
    pairs = []
    for plan in PLANS:
        rows = {}
        for arm in SEARCHES:
            trial = trials[f"{plan.key}_{arm}"]
            rows[arm] = {**trial, **plan.describe(arm), "checks": checks(trial, arm)}
        comparison = discoverability.compare(rows["original"], rows["composting"])
        pairs.append({**comparison, "name": plan.name, "key": plan.key, "note": plan.note})
    hits = [r for r in run["trials"] if r["sku"]]
    evidence = f"House Decaf appeared in {len(hits)} of {len(ORDER)} searches."
    if (
        hits
        and all(r["price"] and r["stock"] == "in_stock" for r in hits)
        and len({r["price"] for r in hits}) == 1
    ):
        evidence += f" Every hit showed £{hits[0]['price']} and in stock."
    if hits and all(r["plan"] == "Unknown" and not r["variant_url"] for r in hits):
        evidence += " None confirmed a one-off purchase or supplied a variant URL."
    return {
        **{k: v for k, v in run.items() if k not in ("trials", "queries")},
        "readings": readings,
        "labels": LABELS,
        "pairs": pairs,
        "summary": summarise(pairs),
        "evidence": evidence,
        "limits": LIMITS,
        "count": len(ORDER),
    }


def report(study):
    data = overview(study)
    title = "Shopper intent and query transformation"
    if not data:
        return {"title": title, "answer": "Select a UK Grind decaf pod project."}
    lines = [
        f"{data['pairs'][0]['original']['at'][:10]} · GB · Grind UCP",
        data["summary"],
        data["evidence"],
    ]
    for arm, reading in data["readings"].items():
        source = "Reviewer" if reading["reviewed"] else "Proposed"
        lines.append(f"{arm.title()} · {source} · {LABELS[reading['task']]} · {reading['action']}")
        if reading["suggestion"]:
            first = QUERIES[f"{reading['suggestion']}_{arm}"]
            lines.append(
                f"Candidate starting query · “{first}”. Recheck all original requirements."
            )
    lines.append(LIMITS)
    return {"title": title, "answer": "\n".join(lines), "intent": data}

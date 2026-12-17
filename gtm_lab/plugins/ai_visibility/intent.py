"""Separate shopper evidence, reviewer judgement, proposed searches and real retrieval."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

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
DESTINATION_ISSUES = {
    "missing": "No variant URL returned",
    "shared": "Variant URL points to the shared product page",
    "unconfirmed": "House Decaf variant URL unconfirmed",
}


class Review(Value):
    arm: Literal["original", "composting"]
    task: Literal["compare", "fit", "unclear"]
    prompt_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class ReviewPromptChanged(ValueError):
    pass


def record_review(state, review):
    if review is None:
        raise ValueError("Choose a shopper question and a task.")
    source = ucp.digest(SEARCHES[review.arm])
    if review.prompt_digest != source:
        raise ReviewPromptChanged("The shopper question changed. Reload it before saving.")
    current = state.get("intent_reviews", {})
    return {
        **current,
        review.arm: {
            "task": review.task,
            "at": datetime.now(UTC).isoformat(),
            "source": source,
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
    prompt_digest = ucp.digest(prompt)
    if review and review["source"] != prompt_digest:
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
        "prompt_digest": prompt_digest,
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
    link = details.get("variant_url")
    destination = (
        "exact"
        if link == ucp.HOUSE
        else "shared"
        if link == ucp.TASTER
        else "unconfirmed"
        if details.get("has_variant_url")
        else "missing"
    )
    return {
        **row,
        "plan": details.get("plan", "Unknown"),
        "original_claim": details.get("original", False),
        "compost_claim": details.get("home_compostable", False),
        "original_affirmed": details.get("original_affirmed", False),
        "compost_affirmed": details.get("compost_affirmed", False),
        "variant_destination": destination,
        "variant_url": destination == "exact",
    }


def scan():
    return discoverability.run_searches(
        ORDER, QUERIES, measure, "Could not verify every rewrite. Previous results retained."
    )


def variant_destination(row):
    # Earlier trials recorded presence only, so a URL of unknown identity stays unconfirmed.
    return row.get(
        "variant_destination", "missing" if row.get("variant_url") is False else "unconfirmed"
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
    if row.get("original_affirmed") is not True:
        issues.append("Check Original compatibility")
    if arm == "composting" and row.get("compost_affirmed") is not True:
        issues.append("Check home composting claim")
    if issue := DESTINATION_ISSUES.get(variant_destination(row)):
        issues.append(issue)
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
        (
            f"With home composting added, the full question gave {movement(full)} "
            f"and “{category['original']['query']}” gave {movement(category)}."
        )
    ]
    if (full["change"] or 0) * (category["change"] or 0) < 0:
        lines.append("The direction reversed when we shortened the question.")
    broad = pairs[-1]
    if all(broad[arm]["position"] == 1 for arm in SEARCHES):
        lines.append(
            "Both searches whose wording omitted the decaf requirement placed the group first."
        )
    return " ".join(lines)


def matches_plan(run, displayed_queries):
    return (
        run is not None
        and run.get("queries") == QUERIES == displayed_queries
        and [r.get("arm") for r in run.get("trials", [])] == list(ORDER)
    )


def overview(study):
    if not study.merchant:
        return None
    context = {
        "readings": {
            key: interpret(prompt, study.merchant.get("intent_reviews", {}).get(key))
            for key, prompt in SEARCHES.items()
        },
        "labels": LABELS,
        "limits": LIMITS,
        "count": len(ORDER),
    }
    descriptions = {f"{plan.key}_{arm}": plan.describe(arm) for plan in PLANS for arm in SEARCHES}
    displayed_queries = {step: desc["query"] for step, desc in descriptions.items()}
    saved = study.merchant.get("intent")
    if matches_plan(saved, displayed_queries):
        run = saved
        origin = run["origin"]
    else:
        run = json.loads(REFERENCE.read_text())
        if not matches_plan(run, displayed_queries):
            return {
                **context,
                "version": ucp.VERSION,
                "origin": None,
                "pairs": [],
                "summary": "No measured results are available for the current query plan.",
                "evidence": None,
            }
        origin = run["origin"]
        if saved is not None:
            origin += " · Saved project used a different plan"

    trials = {row["arm"]: row for row in run["trials"]}
    pairs = []
    for plan in PLANS:
        rows = {}
        for arm in SEARCHES:
            step = f"{plan.key}_{arm}"
            trial = trials[step]
            destination = variant_destination(trial)
            rows[arm] = {
                **trial,
                **descriptions[step],
                "variant_destination": destination,
                "variant_url": destination == "exact",
                "checks": checks(trial, arm),
            }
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
    if hits and all(r["plan"] == "Unknown" for r in hits):
        evidence += " None confirmed a one-off purchase."
    if hits:
        destinations = {variant_destination(r) for r in hits}
        if destinations == {"missing"}:
            evidence += " No variant URLs were returned."
        elif "exact" not in destinations:
            evidence += " No recognised House Decaf variant URL was confirmed."
    return {
        **{k: v for k, v in run.items() if k not in ("trials", "queries")},
        **context,
        "origin": origin,
        "pairs": pairs,
        "summary": summarise(pairs),
        "evidence": evidence,
    }


def report(study):
    data = overview(study)
    title = "Shopper intent and query transformation"
    if not data:
        return {"title": title, "answer": "Select a UK Grind decaf pod project."}
    if data["pairs"]:
        lines = [
            f"{data['pairs'][0]['original']['at'][:10]} · GB · Grind UCP",
            data["summary"],
            data["evidence"],
        ]
    else:
        lines = ["GB · Grind UCP", data["summary"]]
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

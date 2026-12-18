"""Paired counterfactuals for the UK Grind trial pack. No network or project writes."""

import json
from collections import Counter
from functools import lru_cache
from itertools import combinations, product

from .. import collection, intent, retrieval
from ..discovery import supported
from ..hypotheses import feed_gate
from ..merchant_pages import HOUSE, TASTER
from ..query_plans import SEARCHES
from . import storefront
from .landing import PLAN

CHANGES = {
    "title": {
        "name": "Name the blend",
        "before": "Grind Decaf 10 pods",
        "after": "Grind House Decaf 10 pods",
        "action": "Specify the blend on the variant record. The comparison assumes the assistant copies this name.",
        "owner": "Product content",
        "effort": 1,
        "test": "Hold the URL fixed. Reject if unique matches fail to increase or regular House is mislabelled.",
    },
    "url": {
        "name": "Supply the Decaf link",
        "before": TASTER,
        "after": HOUSE,
        "action": "For PODTRIAL-D only, supply the verified variant URL instead of the shared range URL.",
        "owner": "Merchant operations",
        "effort": 2,
        "test": "Check the submitted link and ingestion. Reject if citations still drop the selector or show another blend.",
    },
    "priority": {
        "name": "Respect explicit links",
        "before": "Default, saved choice or requested blend",
        "after": "Valid URL variant first, original rule otherwise",
        "action": "Apply a valid requested variant before any stored preference. Leave shared pages unchanged.",
        "owner": "Storefront engineering",
        "effort": 3,
        "test": "In staging, repeat both links after saving each blend. Reject if a valid explicit choice is lost or a shared page changes.",
    },
    "fallback": {
        "name": "Retry a category query",
        "before": "Full shopper request only",
        "after": "One fallback to decaf coffee pods, retaining home compostable when requested",
        "action": "In an owned retrieval tool, try the paired category query once if the full request misses the cutoff. Retain the shopper constraints.",
        "owner": "Search engineering",
        "effort": 2,
        "test": "Hold depth fixed. Reject if fresh queries fail to recover more qualified offers or add any wrong-blend destinations.",
    },
}
VIEWS = {
    "all": "All assumptions",
    "kept": "Selector retained",
    "stripped": "Selector dropped",
    "strict": "Require one-off proof",
    "original": "Original prompt",
    "composting": "Composting prompt",
}
LIMITS = (
    "Synthetic combinations count equally. They are not shopper frequencies or estimates of AI ranking, sales or checkout. "
    "Only Grind has a catalogue cutoff. The panel was assembled after the original answers. Purchase terms need independent confirmation."
)


@lru_cache(maxsize=4)
def card_match(named, direct):
    # Controlled foil, not an added live listing. A generic card can fit two blends.
    rows = []
    for target in (True, False):
        rows.append(
            {
                "id": "target" if target else "foil",
                "kind": "Brand",
                "label": "Grind",
                "blend": "House decaf" if target else "Dark decaf",
                "pack": 10,
                "sku": "PODTRIAL-D" if target else "",
                "variant_url": HOUSE if target else "",
                "url": TASTER,
                "gtin": "",
                "conflict": False,
                "product_id": None,
                "price": "£4.75",
                "availability": "Order option",
            }
        )
    line = collection.Line(
        role="Recommended",
        quote=CHANGES["title"]["after" if named else "before"],
        link=HOUSE if direct else TASTER,
    )
    result = collection.match(line, rows)
    return result["state"] == "Listing match" and [r["sku"] for r in result["candidates"]] == [
        "PODTRIAL-D"
    ]


def validate_inputs(study, evidence, panel):
    if not evidence or "different plan" in evidence["origin"]:
        raise ValueError("Refresh the paired intent study.")
    offers = panel["offers"]
    targets = [o for o in offers if o["id"] == "grind"]
    if (
        len(targets) != 1
        or targets[0]["url"] != TASTER
        or targets[0]["pence"] != 475
        or retrieval.blocked(targets[0])
        or len({o["id"] for o in offers}) != len(offers)
    ):
        raise ValueError("Reconcile the ranking panel.")
    for key in ("grind", "variant"):
        page = study.merchant["pages"][key]
        if (
            any(page.get(k) != v for k, v in PLAN["offer"].items())
            or page.get("error")
            or page["buy"]
            != ("House · PODTRIAL-H" if key == "grind" else "House Decaf · PODTRIAL-D")
        ):
            raise ValueError("Refresh the storefront comparison.")
    pairs = {p["key"]: p for p in evidence["pairs"]}
    if len(pairs) != len(evidence["pairs"]):
        raise ValueError("Duplicate query pair.")
    inputs = {}
    for arm in SEARCHES:
        for key in ("full", "category"):
            row = pairs[key][arm]
            position = row["position"]
            if (
                row["status"] != "Returned"
                or row["sku"] != "PODTRIAL-D"
                or row["variant_url"] is not False
                or type(position) is not int
                or not 1 <= position <= len(row["ids"])
                or row["ids"][position - 1] != PLAN["offer"]["group"]
                or row["ids"].count(PLAN["offer"]["group"]) != 1
                or row["price"] != PLAN["offer"]["price"]
                or row["stock"] != "in_stock"
                or row["plan"] not in {"Unknown", "Not required", "Required"}
                or row.get("original_affirmed") is not True
                or (arm == "composting" and row.get("compost_affirmed") is not True)
            ):
                raise ValueError(
                    "Unexpected baseline. Recheck the fixed SKU, offer and destination."
                )
            inputs[arm, key] = row
    return inputs


def routes(inputs, offers):
    """Keep the same shortlist policy, panel and shopper intent on both sides."""
    table = Counter()
    for arm, depth, (_, rules) in product(SEARCHES, (3, 5, 10), retrieval.POLICIES.values()):
        order = retrieval.rank(offers, rules, arm == "composting")
        for strict in (False, True):
            eligible = []
            for key in ("full", "category"):
                row = inputs[arm, key]
                eligible.append(
                    retrieval.gate(row, depth) == "Included"
                    and row.get("original_affirmed") is True
                    and (arm != "composting" or row.get("compost_affirmed") is True)
                    and (not strict or row["plan"] == "Not required")
                )
            table[arm, strict, eligible[0], eligible[1], "grind" in order[:3]] += 1
    return table


def measure(table, store, changes):
    counts = {
        view: dict.fromkeys(
            (
                "total",
                "retrieved",
                "shortlist",
                "matched",
                "exact",
                "visible",
                "aligned",
                "unsafe",
                "new_unsafe",
                "rescued",
                "retries",
            ),
            0,
        )
        for view in VIEWS
    }
    # Aggregate equally weighted routes only when all downstream inputs coincide.
    for (arm, strict, full, category, ranked), weight in table.items():
        retry = not full and "fallback" in changes
        found = full or (retry and category)
        shown = found and ranked
        for kept, named, rule, saved in product(
            (True, False), (True, False), storefront.RULES, storefront.HISTORY
        ):
            direct = kept and "url" in changes
            matched = shown and card_match(named or "title" in changes, direct)
            active = "link" if direct and "priority" in changes else rule
            page = store["variant" if direct else "grind", active, saved]
            visible = shown and page["visible"] == storefront.DECAF
            correct = visible and page["buy"] == storefront.DECAF and page["verified"]
            unsafe = shown and not correct
            baseline = store["grind", rule, saved]
            prior_unsafe = (
                full
                and ranked
                and not (
                    baseline["visible"] == baseline["buy"] == storefront.DECAF
                    and baseline["verified"]
                )
            )
            for view in ("strict",) if strict else ("all", arm, "kept" if kept else "stripped"):
                c = counts[view]
                c["total"] += weight
                c["retrieved"] += weight * found
                c["shortlist"] += weight * shown
                c["matched"] += weight * matched
                c["exact"] += weight * (shown and direct)
                c["visible"] += weight * visible
                c["aligned"] += weight * (matched and correct)
                c["unsafe"] += weight * unsafe
                c["new_unsafe"] += weight * (unsafe and not prior_unsafe)
                c["rescued"] += weight * (prior_unsafe and correct)
                c["retries"] += weight * retry
    return counts


def prioritise(options, view):
    base = options[0]["counts"][view]

    def key(option):
        row = option["counts"][view]
        return (
            row["new_unsafe"],
            -row["aligned"],
            option["effort"],
            -row["matched"],
            option["changes"],
        )

    return [
        o["id"]
        for o in sorted(options[1:], key=key)
        if o["counts"][view]["aligned"] > base["aligned"] and not o["counts"][view]["new_unsafe"]
    ]


def simulate(inputs, panel, model):
    store = {
        (r["arm"], r["rule"], r["saved"]): r for r in model["cases"] if r["linked"] and r["listed"]
    }
    table = routes(inputs, panel["offers"])
    options = []
    for size in range(len(CHANGES) + 1):
        for changes in combinations(CHANGES, size):
            options.append(
                {
                    "id": "+".join(changes) or "baseline",
                    "changes": list(changes),
                    "effort": sum(CHANGES[k]["effort"] for k in changes),
                    "counts": measure(table, store, changes),
                }
            )
    by_id = {o["id"]: o for o in options}
    for option in options:
        option["without"] = {}
        for key in option["changes"]:
            other = "+".join(c for c in option["changes"] if c != key) or "baseline"
            option["without"][key] = {
                view: counts["aligned"] for view, counts in by_id[other]["counts"].items()
            }
    return {"options": options, "order": {v: prioritise(options, v) for v in VIEWS}}


def overview(study, evidence=None):
    if not study.merchant or not supported(study.data.brief):
        return None
    if not collection.validation_eligible(study, ["ChatGPT Search"]):
        return {
            "origin": "simulation",
            "error": "Comparison withheld. This fixed scenario requires an Original-compatible decaf ten-pack under £6 before delivery, available without a subscription.",
        }
    try:
        evidence = intent.overview(study) if evidence is None else evidence
        panel = json.loads(retrieval.PANEL.read_text())
        inputs = validate_inputs(study, evidence, panel)
        model = storefront.verified()
        result = simulate(inputs, panel, model)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return {
            "origin": "simulation",
            "error": "Comparison withheld. Verify the UK ten-pack, Original compatibility and home-composting claims, shared links, paired search results, ranking panel and local storefront study before replaying. Earlier records without affirmative claim evidence need a new check.",
        }
    landing = study.merchant.get("landing_result")
    return {
        "origin": "simulation",
        "version": "grind-impact-v1",
        "changes": CHANGES,
        "views": VIEWS,
        "limits": LIMITS,
        "feed": feed_gate(study.merchant),
        "landing": landing["next"]
        if landing
        else "No project landing test. Verify both links on an approved staging site before proposing changes.",
        "source": evidence["origin"],
        "panel": panel["reviewed"],
        "storefront": model["product"]["date"],
        "queries": [
            {k: r[k] for k in ("query", "position", "at", "plan")} for r in inputs.values()
        ],
        "policies": [name for name, _ in retrieval.POLICIES.values()],
        **result,
    }


def report(study):
    title = "Intervention impact"
    data = overview(study)
    if not data or data.get("error"):
        return {
            "title": title,
            "answer": data["error"]
            if data
            else "Select the UK Grind decaf pod campaign for this simulation.",
        }
    options = {o["id"]: o for o in data["options"]}
    base = options["baseline"]["counts"]["all"]
    shortlist = data["order"]["all"]
    lines = [
        f"Simulation only. The shared-link baseline aligned {base['aligned']} of {base['total']} combinations. Alignment requires a top-three card, unique product match, visible House Decaf and matching HTML buy target."
    ]
    if shortlist:
        best = options[shortlist[0]]
        row = best["counts"]["all"]
        lines.append(
            f"First staging candidate · {' + '.join(CHANGES[c]['name'] for c in best['changes'])}. It aligned {row['aligned']} of {base['total']} cases. {row['unsafe']} top-three cards still led to a blend or buy-target mismatch, including {row['new_unsafe']} new mismatches. Relative effort {best['effort']} points."
        )
        for k in best["changes"]:
            lines.append(
                f"Omitting “{CHANGES[k]['name']}” leaves {best['without'][k]['all']} aligned cases."
            )
        lines.append(
            f"Aligned cases with the selector dropped · {best['counts']['stripped']['aligned']}. With one-off proof required · {best['counts']['strict']['aligned']}."
        )
    else:
        lines.append(
            "No proposal improved alignment without adding blend or buy-target mismatches. Resolve the evidence gaps first."
        )
    retry = options["fallback"]["counts"]["all"]
    lines.append(
        f"The category retry alone changed top-three appearances from {base['shortlist']} to {retry['shortlist']} and introduced {retry['new_unsafe']} wrong destinations."
    )
    if shortlist:
        lines.extend(f"{CHANGES[k]['owner']} · {CHANGES[k]['test']}" for k in best["changes"])
    lines.extend([data["landing"], data["feed"], LIMITS])
    return {
        "title": title,
        "origin": "simulation",
        "answer": "\n".join(lines),
        "proposals": [
            {**o, "counts": o["counts"]["all"]}
            for o in data["options"]
            if len(o["changes"]) <= 1 or o["id"] in shortlist[:1]
        ],
        "designs": CHANGES,
    }

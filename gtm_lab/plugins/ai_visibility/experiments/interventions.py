"""Paired counterfactuals for the UK Grind trial pack. No network or project writes."""

import json
import re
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

DARK_VARIANT = (
    r"(?:dark(?:[ -]+blend)?[ -]+decaf(?:feinated)?|dark[ -]+blend|"
    r"decaf(?:feinated)?[ -]+dark[ -]+blend|grind[ -]+dark(?![ -]+(?:roast(?:ed)?|chocolate)\b)|"
    r"dark(?=[ -]+(?:ten[ -]?pack|10[ -]?(?:pod|pack)|pods?|capsules?)\b))"
)
DARK_EXCLUSION = re.compile(
    rf"\b(?:not|without|excluding|exclude|except(?: for)?)\s+(?:the\s+)?{DARK_VARIANT}\b",
    re.IGNORECASE,
)
DARK_COMPARISON = re.compile(
    rf"\b(?:compared\s+(?:with|to)|versus|vs\.?|against|rather\s+than|relative\s+to)\s+(?:the\s+)?{DARK_VARIANT}\b",
    re.IGNORECASE,
)
HOUSE_DARK_COMPARISON = re.compile(
    rf"\bcompar(?:e|ing)\s+(?:the\s+)?(?:grind\s+)?house(?:[ -]+blend)?[ -]+decaf(?:feinated)?\s+(?:with|and|to)\s+(?:the\s+)?(?:grind\s+)?{DARK_VARIANT}\b",
    re.IGNORECASE,
)


class UnobservedDepth(ValueError):
    """The returned page does not establish exclusion at every modelled depth."""


def dark_requested(brief):
    # Guardrails can name a negative control; only inspect the requested scope.
    for field in ("item", "goal", "audience", "question"):
        text = DARK_EXCLUSION.sub("", brief.get(field, ""))
        if field != "item":
            text = HOUSE_DARK_COMPARISON.sub("", text)
            text = DARK_COMPARISON.sub("", text)
        if re.search(rf"\b{DARK_VARIANT}\b", text, re.IGNORECASE):
            return True
    return False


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

    def usable(row, arm):
        if not isinstance(row, dict):
            return False
        position = row.get("position")
        ids = row.get("ids")
        return bool(
            row.get("status") == "Returned"
            and row.get("sku") == "PODTRIAL-D"
            and row.get("variant_url") is False
            and intent.variant_destination(row) in ("missing", "shared")
            and type(position) is int
            and isinstance(ids, list)
            and 1 <= position <= len(ids)
            and ids[position - 1] == PLAN["offer"]["group"]
            and ids.count(PLAN["offer"]["group"]) == 1
            and row.get("price") == PLAN["offer"]["price"]
            and row.get("stock") == "in_stock"
            and row.get("plan") in ("Unknown", "Not required", "Required")
            and row.get("original_affirmed") is True
            and (arm != "composting" or row.get("compost_affirmed") is True)
        )

    def absent(row):
        if not isinstance(row, dict):
            return False
        ids = row.get("ids")
        more = row.get("more")
        return bool(
            row.get("status") == "Group outside this page"
            and row.get("position") is None
            and row.get("sku") is None
            and isinstance(ids, list)
            and all(isinstance(value, str) for value in ids)
            and len(ids) == len(set(ids))
            and PLAN["offer"]["group"] not in ids
            and (more is None or type(more) is bool)
        )

    inputs = {}
    for arm in SEARCHES:
        for key in ("full", "category"):
            row = pairs.get(key, {}).get(arm)
            if key == "full" and absent(row):
                if any(
                    retrieval.gate(row, depth) == retrieval.DEPTH_UNKNOWN for depth in (3, 5, 10)
                ):
                    raise UnobservedDepth(
                        "The target's exclusion is unknown at an unobserved depth."
                    )
                inputs[arm, key] = row
            elif usable(row, arm):
                inputs[arm, key] = row
            elif key == "full":
                raise ValueError(
                    "Unexpected baseline. Recheck the fixed SKU, offer and destination."
                )
            else:
                inputs[arm, key] = None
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
                    row is not None
                    and retrieval.gate(row, depth) == "Included"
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
    fallback_available = all(inputs[arm, "category"] is not None for arm in SEARCHES)
    changes_available = [k for k in CHANGES if k != "fallback" or fallback_available]
    options = []
    for size in range(len(changes_available) + 1):
        for changes in combinations(changes_available, size):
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
    return {
        "options": options,
        "order": {v: prioritise(options, v) for v in VIEWS},
        "fallback_available": fallback_available,
    }


def overview(study, evidence=None):
    if not study.merchant or not supported(study.data.brief):
        return None
    if dark_requested(study.data.brief):
        return {
            "origin": "simulation",
            "error": "Comparison withheld. This fixed simulation targets House Decaf, while the campaign names Dark Decaf.",
        }
    from ..pilots.grind_tasks import validation_eligible

    if not validation_eligible(study, ["ChatGPT Search"]):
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
    except UnobservedDepth:
        return {
            "origin": "simulation",
            "error": "Comparison withheld. The full search did not observe enough results to establish exclusion at every modelled depth.",
        }
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return {
            "origin": "simulation",
            "error": "Comparison withheld. Verify the UK ten-pack, Original compatibility and home-composting claims, shared links, paired search results, ranking panel and local storefront study before replaying. Earlier records without affirmative claim evidence need a new check.",
        }
    landing = study.merchant.get("landing_result")
    return {
        "origin": "simulation",
        "version": "grind-impact-v1",
        "changes": {
            k: value
            for k, value in CHANGES.items()
            if k != "fallback" or result["fallback_available"]
        },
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
            {k: r[k] for k in ("query", "position", "at", "plan")}
            for r in inputs.values()
            if r is not None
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
    if "fallback" in options:
        retry = options["fallback"]["counts"]["all"]
        lines.append(
            f"The category retry alone changed top-three appearances from {base['shortlist']} to {retry['shortlist']} and introduced {retry['new_unsafe']} wrong destinations."
        )
    else:
        lines.append(
            "Category retry comparisons are withheld until both fallback searches are verified."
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
        "designs": data["changes"],
    }

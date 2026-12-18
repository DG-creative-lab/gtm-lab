"""Choose the smallest verified repair for the UK Grind ten-pack reproduction."""

import json
import re
from hashlib import sha256
from itertools import product
from pathlib import Path

from ..discovery import supported
from . import diagnosis as dx

CATALOGUE = dx.DATA / "grind-ten-pack.json"
REPLAY = dx.DATA / "blend-regression.json"
DRIVER = dx.ROOT / "frontend/blend-regression.mjs"
POLICY = DRIVER.with_name("blend-policy.mjs")
SCORER = dx.ROOT / "evaluations/blend_regression.py"
MODES = tuple(dx.RULES)
LABELS = {
    "baseline": "No change",
    "render": "Initial render only",
    "startup": "Startup only",
    "render+startup": "Initial render and startup",
}
TARGETS = ("House Decaf", "Dark Decaf")
GROUPS = (*TARGETS, "Other blends", "Shared page", "Invalid link", "Tracked links")


def design():
    archive, diagnostic = dx.verified()
    raw = CATALOGUE.read_bytes()
    if (
        sha256(raw).hexdigest()
        != "161961ef2fcf956dc49894ba66ed6fef47da8acd83f21be4eff270563d58af36"
    ):
        raise ValueError("Check the dated catalogue")
    source = json.loads(raw)
    variants = source["variants"]
    if (
        source["sources"] != [archive["pages"][k]["digest"] for k in ("shared", "house")]
        or any(len({v[k] for v in variants}) != 21 for k in ("id", "sku", "name"))
        or len(variants) != 21
    ):
        raise ValueError("Verify complete, distinct ten-pack identities")
    ids = {v["name"]: v["id"] for v in variants}
    if any(ids[k] != v for k, v in dx.setup()[1]["ids"].items()):
        raise ValueError("Unexpected selector")
    # Enumerate independent changes. Both must survive the already-working control.
    policies = {}
    for render, startup in product((False, True), repeat=2):
        changes = {"render": render, "startup": startup}
        policies["+".join(k for k, v in changes.items() if v) or "baseline"] = changes
    queries = [
        {
            "search": "?variant=" + v["id"],
            "switch": (i + 1) % len(variants),
            "name": v["name"],
            "group": v["name"] if v["name"] in TARGETS else "Other blends",
        }
        for i, v in enumerate(variants)
    ]
    a, b = (ids[k] for k in TARGETS)
    extra = [
        "?variant=",
        "?variant=999999",
        "?variant=" + a + "x",
        "?variant=" + a + "&variant=" + b,
        "?variant=" + a + "&variant=" + a,
        "?variant=%20" + a,
    ]
    queries.append({"search": "", "switch": 0, "name": None, "group": "Shared page"})
    queries.extend({"search": s, "switch": 0, "name": None, "group": "Invalid link"} for s in extra)
    for search, name in zip(
        ("?utm_source=test&variant=" + a, "?variant=" + b + "&ref=test"), TARGETS, strict=True
    ):
        queries.append({"search": search, "switch": 0, "name": name, "group": "Tracked links"})
    return {
        "variants": variants,
        "histories": [None, *ids, "Removed blend"],
        "queries": queries,
        "policies": policies,
        "modes": list(MODES),
        "diagnostic": diagnostic["digest"],
    }


def assignments(plan):
    for query in plan["queries"]:
        group, name = query["group"], query["name"]
        for policy, mode, saved in product(plan["policies"], plan["modes"], plan["histories"]):
            yield policy, mode, query, saved, group, name


def digest(plan, record):
    return sha256(
        json.dumps([plan, record], sort_keys=True).encode()
        + DRIVER.read_bytes()
        + POLICY.read_bytes()
        + SCORER.read_bytes()
        + Path(__file__).read_bytes()
    ).hexdigest()


def choose(plan, scores):
    """Fail closed on incomplete coverage. Reject any incorrect stage or changed preference."""
    expected = {k: 0 for k in GROUPS}
    for key, _, _, _, group, _ in assignments(plan):
        if key == "baseline":
            expected[group] += 1
    if set(scores) != set(plan["policies"]):
        raise ValueError("Missing candidate")
    winners = []
    for key, score in scores.items():
        if score["total"] != expected or set(score["passed"]) != set(expected):
            raise ValueError("Incomplete regression coverage")
        if not all(type(n) is int and 0 <= n <= expected[k] for k, n in score["passed"].items()):
            raise ValueError("Invalid result count")
        if (score["example"] is None) != (score["passed"] == expected):
            raise ValueError("Inconsistent regression evidence")
        if score["passed"] == expected:
            winners.append(key)
    return min(winners, key=lambda key: sum(plan["policies"][key].values()), default=None)


def verified():
    plan = design()
    data = json.loads(REPLAY.read_text())
    checksum = data.pop("digest")
    if not re.fullmatch(r"\d+(?:\.\d+){1,4}", data["browser"]) or checksum != digest(plan, data):
        raise ValueError("Stale regression evidence")
    return plan, data, choose(plan, data["scores"]), checksum


def report(study, entries):
    title = "Storefront repair and regression checks"
    if not supported(study.data.brief):
        return {
            "title": title,
            "answer": "This local repair covers only the UK Grind decaf ten-pack.",
        }
    try:
        plan, record, winner, checksum = verified()
        context = dx.report(study, entries)["diagnosis"]
        if context["digest"] != plan["diagnostic"]:
            raise ValueError("Diagnosis changed")
    except (ValueError, TypeError, KeyError, AttributeError, OSError):
        return {
            "title": title,
            "answer": "The local regression record or diagnosis is incomplete or stale. Rebuild the browser checks before selecting a repair.",
        }
    if not winner or winner == "baseline":
        return {
            "title": title,
            "answer": "Hold the intervention. The local checks did not establish a passing change against a failing baseline.",
        }
    scores = record["scores"]
    selected = scores[winner]
    count = sum(selected["total"].values())
    targets = selected["passed"]
    answer = (
        f"The local simulation selected {LABELS[winner].lower()}. It passed {count:,} of {count:,} scenarios, including {targets['House Decaf']} for House Decaf and {targets['Dark Decaf']} for Dark Decaf. "
        "Use the exact variant ID when rendering the page and keep it selected as the page starts. A visit leaves the saved choice untouched. The shared page restores that choice or defaults to House."
        "\n\nThe checks cover 21 archived blends. Dark Decaf’s starting behaviour is simulated. The live cause and checkout remain unverified."
    )
    if context["restricted"]:
        answer += " Public checks remain paused."
    return {
        "title": title,
        "answer": answer,
        "repair": {
            "origin": "simulation",
            "digest": checksum,
            "basis": context["basis"],
            "date": context["archive"]["date"],
            "restricted": context["restricted"],
            "browser": record["browser"],
            "winner": winner,
            "variants": plan["variants"],
            "modes": {k: dx.RULES[k][0] for k in MODES},
            "candidates": [
                {"key": k, "label": LABELS[k], "policy": policy, **scores[k]}
                for k, policy in plan["policies"].items()
            ],
            "fits": [m["rule"] for m in context["mechanisms"] if m["fits"]],
            "next": context["next"],
            "rollback": "Reject the change if any selector, saved preference, form value or availability guard fails. Restore the previous theme in staging before further investigation.",
        },
    }

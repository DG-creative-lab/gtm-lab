"""Compare archived initial state, project observations and isolated local replays."""

import json
import re
from hashlib import sha256
from itertools import product

from ..discovery import supported
from . import storefront, variant_probe

ROOT = storefront.ROOT
DRIVER = ROOT / "frontend/diagnosis.mjs"
DATA = ROOT / "data/examples"
ARCHIVE = DATA / "grind-initial-state.json"
ARTIFACT = DATA / "grind-diagnosis.json"
RULES = {
    "initial": ("Keep the theme default", "The selector never changes the initial House controls."),
    "reset": ("Reset after selection", "The page selects decaf, then restores the theme default."),
    "preference": (
        "Saved blend wins",
        "Both links work in a fresh session. Saving House overrides them.",
    ),
    "late": (
        "Apply the link late",
        "House remains until the final update. An early reading can miss the correction.",
    ),
    "link": (
        "Apply the link on startup",
        "An explicit selector wins once the page starts, even with House saved.",
    ),
    "aligned": (
        "Align the initial controls",
        "Use the requested blend from the first render. Keep saved preferences for the shared page.",
    ),
}
ARMS = ("house", "dark", "shared")
HISTORY = (None, "House", "House Decaf")
NAMES = {key: value[0] for key, value in variant_probe.TARGETS.items()} | {"shared": "House"}


def setup():
    archive = json.loads(ARCHIVE.read_text())
    reference = json.loads((DATA / "uk-merchant-pages.json").read_text())
    variants = storefront.product_data()["variants"]
    ids = {name: item["id"] for name, item in variants.items()}
    ids["Dark Decaf"] = variant_probe.URLS["dark"].split("=")[1]
    if archive["date"] != reference["checked"][:10] or set(archive["pages"]) != {"shared", "house"}:
        raise ValueError("Unexpected archived scope")
    for arm, key in (("shared", "grind"), ("house", "variant")):
        page = archive["pages"][arm]
        if page != {
            "digest": reference["pages"][key]["digest"],
            "buy": NAMES[arm],
            "button": "House",
            "label": "House",
            "input": ids["House"],
            "theme": ids["House"],
            "sku": variants["House"]["sku"],
            "blend": "House",
        }:
            raise ValueError("Review the initial state before replaying")
    # Only two archived pages. The Dark Decaf initial state is a counterfactual.
    seeds = {
        key: {k: v[k] for k in ("button", "label", "input", "theme", "buy")}
        for key, v in archive["pages"].items()
    }
    seeds["dark"] = {**seeds["house"], "buy": NAMES["dark"]}
    cases = [
        {"arm": arm, "saved": saved, "rule": rule}
        for rule, arm, saved in product(RULES, ARMS, HISTORY)
    ]
    return archive, {"seeds": seeds, "ids": ids, "cases": cases}


def identify(traces):
    """Blind decision from observed transitions, with no rule or fixture identifiers."""
    matrix = {(row["arm"], row["saved"]): row["states"] for row in traces}
    if len(matrix) != len(traces) or set(matrix) != set(product(ARMS, HISTORY)):
        return None

    def fits(rule):
        for (arm, saved), states in matrix.items():
            direct = arm != "shared"
            linked = NAMES[arm] if direct else saved or "House"
            first = linked if rule == "aligned" and direct else "House"
            preference = saved or linked
            expected = {
                "initial": [first, first, first],
                "reset": [first, linked, first],
                "preference": [first, preference, preference],
                "late": [first, first, linked],
                "link": [first, linked, linked],
                "aligned": [first, linked, linked],
            }
            if states != expected[rule]:
                return False
        return True

    matches = [rule for rule in RULES if fits(rule)]
    return matches[0] if len(matches) == 1 else None


def fingerprint(archive, config, traces):
    model = json.dumps([archive, config, traces], sort_keys=True).encode()
    return sha256(model + DRIVER.read_bytes()).hexdigest()


def verified():
    archive, config = setup()
    data = json.loads(ARTIFACT.read_text())
    traces = data["traces"]
    if (
        not re.fullmatch(r"\d+(?:\.\d+){1,4}", data["browser"])
        or data["digest"] != fingerprint(archive, config, traces)
        or set(traces) != set(RULES)
        or any(identify(rows) != rule for rule, rows in traces.items())
    ):
        raise ValueError("Rebuild the local diagnosis")
    return archive, data


def observations(plan):
    """Current revision only. A stopped visit cannot stand in for a measured selection."""
    profile = {}
    fresh = {}
    if plan and plan["state"] not in {"hold", "running", "ready"}:
        for key, output in (("observation", profile), ("result", fresh)):
            record = plan.get(key)
            if not record or record["basis"] != plan["basis"]:
                continue
            for row in record["rows"]:
                if row["visible"] and row["verdict"] in {"control", "match", "mismatch"}:
                    output[row["arm"]] = row["visible"]
    return profile, fresh


def compatible(rows, profile, fresh):
    """Hypothetical settled readings. Each profile comparison uses one consistent history."""
    grid = {(r["arm"], r["saved"]): r["states"][-1] for r in rows}
    if not profile and not fresh:
        return []
    if not all(grid[arm, None] == name for arm, name in fresh.items()):
        return []
    return [
        saved
        for saved in (HISTORY if profile else (None,))
        if all(grid[arm, saved] == name for arm, name in profile.items())
    ]


def next_check(traces):
    """Minimise the largest group of mechanisms still indistinguishable after a trace."""
    choices = []
    for saved, arm in product(HISTORY, ("house", "dark")):
        groups = {}
        for rule, rows in traces.items():
            if rule == "aligned":
                continue
            states = next(r["states"] for r in rows if (r["arm"], r["saved"]) == (arm, saved))
            groups.setdefault(tuple(states), []).append(RULES[rule][0])
        choices.append(
            {
                "arm": arm,
                "saved": saved,
                "outcomes": [{"states": list(t), "rules": labels} for t, labels in groups.items()],
            }
        )
    return min(choices, key=lambda c: max(len(o["rules"]) for o in c["outcomes"]))


def report(study, entries):
    title = "Storefront diagnosis"
    if not supported(study.data.brief):
        return {"title": title, "answer": "This reproduction covers the UK Grind ten-pack only."}
    try:
        archive, data = verified()
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        return {
            "title": title,
            "answer": "The local browser evidence is missing or stale. Rebuild the diagnosis before interpreting it.",
        }
    plan = variant_probe.report(study, entries).get("probe") if study.data.replication else None
    profile, fresh = observations(plan)
    restricted = bool(plan and (plan.get("result") or {}).get("state") == "restricted")
    mechanisms = []
    for rule, (label, explanation) in RULES.items():
        rows = data["traces"][rule]
        fits = compatible(rows, profile, fresh) if rule != "aligned" else []
        mechanisms.append(
            {"rule": rule, "label": label, "explanation": explanation, "fits": fits, "rows": rows}
        )
    matches = [m["label"] for m in mechanisms if m["fits"]]
    check = next_check(data["traces"])
    next_step = (
        "In merchant-approved staging, trace the initial HTML, first script selection and final form value for "
        + NAMES[check["arm"]]
        + (" with " + check["saved"] + " saved" if check["saved"] else " in a fresh profile")
        + ". This separates the default, saved and requested blends. Compare with a fresh profile and repeat across both selectors and the shared control. Keep feed links unchanged."
    )
    answer = "The first mismatch is in the archived House Decaf HTML. Its buy link pointed to decaf, while the theme, selected button, tasting note and hidden field all started on regular House. No saved preference is needed to produce that split. We simulated Dark Decaf’s initial state because its HTML was unavailable."
    if profile:
        shown = ", ".join(NAMES[k] + " → " + name for k, name in profile.items() if k != "shared")
        if shown:
            answer += "\n\nSame browser profile · " + shown + "."
    if fresh:
        answer += (
            "\n\nFresh sessions · "
            + ", ".join(
                ("Shared page" if k == "shared" else NAMES[k]) + " → " + v for k, v in fresh.items()
            )
            + "."
        )
    if profile or fresh:
        if matches:
            answer += (
                " Assuming the observations were final, the matching simulations are “"
                + "”, “".join(matches)
                + "”."
            )
        else:
            answer += " No tested scenario explains all observed selections as final. Check timing and look for other mechanisms."
    if restricted:
        answer += " The controlled run stopped on restricted access. Public checks remain paused."
    answer += "\n\nThe live cause and checkout outcome remain unresolved. " + next_step
    return {
        "title": title,
        "answer": answer,
        "diagnosis": {
            "origin": "simulation",
            "archive": archive,
            "profile": profile,
            "fresh": fresh,
            "restricted": restricted,
            "basis": plan["basis"] if plan else None,
            "browser": data["browser"],
            "digest": data["digest"],
            "mechanisms": mechanisms,
            "check": check,
            "next": next_step,
        },
    }

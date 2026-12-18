"""Counterfactuals for a two-blend, UK ten-pack fixture. Never campaign observations."""

import json
from hashlib import sha256
from itertools import product
from pathlib import Path

from .. import merchant_pages as pages
from ..discovery import supported
from .landing import PLAN

ROOT = Path(__file__).resolve().parents[4]
ARTIFACT = ROOT / "frontend/public/storefront-study.json"
VERSION = "grind-storefront-v1"
HOUSE = "House"
DECAF = "House Decaf"
RULES = ("default", "memory", "link")
HISTORY = (None, HOUSE, DECAF)


def product_data():
    """Pin the two identities and their price to the original reference records."""
    folder = ROOT / "data/examples"
    catalogue = json.loads((folder / "grind-ucp.json").read_text())["checks"]
    website = json.loads((folder / "uk-merchant-pages.json").read_text())
    variants = {}
    for name, key, arm, sku in (
        (HOUSE, "default", "grind", "PODTRIAL-H"),
        (DECAF, "selected", "variant", "PODTRIAL-D"),
    ):
        record = catalogue[key]
        observed = website["pages"][arm]
        if (
            record["status"] != "Returned"
            or record["url"] != pages.TASTER
            or record["blend"] != name
            or record["sku"] != sku
            or not record["id"].isdigit()
            or record["price"] != PLAN["offer"]["price"]
            or record["stock"] != "in_stock"
            or observed["buy"] != f"{name} · {sku}"
            or any(observed[k] != v for k, v in PLAN["offer"].items())
        ):
            raise ValueError("Reconcile the ten-pack references before simulating.")
        variants[name] = {"id": record["id"], "sku": sku}
    if (
        variants[HOUSE]["id"] == variants[DECAF]["id"]
        or pages.TASTER + "?variant=" + variants[DECAF]["id"] != pages.HOUSE
    ):
        raise ValueError("Unexpected ten-pack selector.")
    return {
        "variants": variants,
        "price": PLAN["offer"]["price"],
        "group": PLAN["offer"]["group"],
        "date": website["checked"][:10],
    }


def assignments():
    for arm, saved, rule, linked, listed in product(
        ("grind", "variant"), HISTORY, RULES, (True, False), (True, False)
    ):
        yield {"arm": arm, "saved": saved, "rule": rule, "linked": linked, "listed": listed}


def predict(case):
    """Independent expectations. Metadata changes have no path to the blend control."""
    direct = case["arm"] == "variant"
    if case["rule"] == "default":
        visible = HOUSE
    elif case["rule"] == "memory" and case["saved"]:
        visible = case["saved"]
    else:
        visible = DECAF if direct else case["saved"] or HOUSE
    return {
        **case,
        "visible": visible,
        "buy": DECAF if direct and case["linked"] else HOUSE,
        "verified": case["listed"],
    }


def expected():
    return {
        "origin": "simulation",
        "version": VERSION,
        "product": product_data(),
        "cases": [predict(c) for c in assignments()],
    }


def digest(dataset):
    check = sha256(json.dumps(dataset, sort_keys=True).encode())
    for script in ("storefront.mjs", "landing.mjs"):
        check.update((ROOT / "frontend" / script).read_bytes())
    return check.hexdigest()


def verified_replay():
    data = json.loads(ARTIFACT.read_text())
    model = expected()
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("browser"), str)
        or not data["browser"]
        or data.get("digest") != digest(model)
        or data.get("model") != model
    ):
        raise ValueError("Storefront verification is stale. Repeat the browser checks.")
    return data


def verified():
    return verified_replay()["model"]


def report(study):
    title = "Storefront simulation"
    if not supported(study.data.brief):
        return {
            "title": title,
            "answer": "This simulation covers the UK Grind decaf ten-pack only.",
        }
    try:
        model = verified()
    except (OSError, KeyError, ValueError):
        return {
            "title": title,
            "answer": "The local simulation needs a new browser check. No result is available.",
        }
    comparison = []
    for rule in RULES:
        rows = [
            r
            for r in model["cases"]
            if r["rule"] == rule and r["linked"] and r["listed"] and r["arm"] == "variant"
        ]
        comparison.append(
            {
                "rule": rule,
                "fresh": rows[0]["visible"],
                "saved_house": rows[1]["visible"],
                "saved_decaf": rows[2]["visible"],
                "decaf": sum(r["visible"] == DECAF for r in rows),
            }
        )
    counts = [f"{r['decaf']}/3" for r in comparison]
    return {
        "title": title,
        "origin": "simulation",
        "rules": comparison,
        "answer": (
            f"Local simulation only. With the Decaf link and unchanged product data, House Decaf appeared in {counts[0]} states when the store always defaulted to House, {counts[1]} when saved choices took priority and {counts[2]} when the explicit link took priority. The three states are no saved blend, saved House and saved House Decaf. These counts give each state equal weight. They do not estimate shopper behaviour.\n"
            "An HTML buy link can point to Decaf while the shopper sees House. Changing only that link or restoring the missing structured offer leaves the displayed blend unchanged under these assumptions.\n"
            "Both a forced default and a saved preference could explain House after an earlier House visit. With merchant permission, test the Decaf link in a clean session and again after saving House. A clean Decaf followed by House would favour persistence. Check the reverse direction and other blends before any change. This simulation cannot establish live behaviour, ranking or sales."
        ),
    }

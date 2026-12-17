"""Compare dated agent-facing catalogue results with this project's merchant evidence."""

import json
from pathlib import Path

from . import ucp
from .identity import gtin_key
from .merchant_pages import HOUSE, TASTER, visible_selection

REFERENCE = Path(__file__).resolve().parents[3] / "data/examples/grind-ucp.json"
LIMIT = "This tests Grind’s UK catalogue with Shopify’s example agent profile. It cannot establish what ChatGPT retrieved, how it ranked offers or what a shopper bought."


def snapshot(state):
    return state.get("protocol") or json.loads(REFERENCE.read_text())


def selection_note(probe):
    checks = probe["checks"]
    default = checks["default"].get("blend")
    selected = checks["selected"].get("blend")
    lookup = checks["lookup"].get("blend")
    if selected == "House":
        return "Grind returned regular House even with House Decaf selected. Recheck the catalogue options."
    if selected != "House Decaf" or lookup != "House Decaf":
        return "The selection and exact lookup have not both confirmed House Decaf. Check each request separately."
    prefix = "The group defaults to regular House. " if default == "House" else ""
    return (
        prefix
        + "Selecting House Decaf by name and looking up its variant ID both returned PODTRIAL-D."
    )


def describe_search(probe):
    search = probe["checks"]["search"]
    if not search.get("position"):
        return f"Search for “{probe['query']}” · {search['status']}."
    page = f"The 10 Pod Box appeared at position {search['position']} of {search['count']} on the first page for “{probe['query']}”."
    return page + (" More products were available." if search["more"] else "")


def link_note(probe):
    item = probe["checks"]["selected"]
    if item.get("blend") != "House Decaf":
        return "Verify the requested variant before comparing destinations."
    links = (item["url"], item["variant_url"])
    if HOUSE in links:
        return (
            "The selected result includes the House Decaf product link. Verify which blend opens."
        )
    if TASTER in links:
        return "The selected result links to the shared product page. No recognised House Decaf storefront link was returned."
    return "No recognised Grind storefront link was found for the selection."


def overview(state):
    if not state:
        return None
    probe = snapshot(state)
    checks = probe["checks"]
    item = checks["selected"]
    page = state["pages"]["variant"]
    group = state["pages"]["grind"]
    warnings = []
    if not group.get("ucp"):
        warnings.append("Current shared-page evidence does not confirm the UCP discovery link.")
    if page.get("error") or group.get("error"):
        warnings.append("Website evidence incomplete. Refresh the merchant pages.")
    if (
        page.get("group") != ucp.GROUP
        or group.get("group") != ucp.GROUP
        or page.get("link") != HOUSE
        or group.get("link") != HOUSE
    ):
        warnings.append(
            "Reconfirm the website group and variant identifiers before relying on the comparison."
        )
    if any(c["status"] != "Returned" for c in checks.values()):
        warnings.append(
            "Some requests did not confirm the expected product. Review the individual results."
        )
    decafs = [c for c in checks.values() if c.get("blend") == "House Decaf"]
    if any(len({c[k] for c in decafs}) > 1 for k in ("price", "stock", "gtin")):
        warnings.append(
            "Catalogue responses differ on price, availability or barcode. Recheck the same variant."
        )
    selected = item if item.get("blend") == "House Decaf" else {}
    if selected and page.get("sku"):
        for field, label in (("sku", "SKU"), ("price", "price"), ("stock", "availability")):
            if (
                not selected[field]
                or selected[field] == "unknown"
                or not page[field]
                or page[field] == "unknown"
            ):
                warnings.append(f"Insufficient data to compare {label}.")
            elif selected[field] != page[field] or (field == "price" and page["currency"] != "GBP"):
                warnings.append(f"Website and catalogue {label} differ. Recheck the offer.")
        if (
            selected["gtin"].isdigit()
            and page["gtin"].isdigit()
            and gtin_key(selected["gtin"]) != gtin_key(page["gtin"])
        ):
            warnings.append("GTIN conflict. Verify the pack before combining evidence.")

    def link(url):
        return (
            "House Decaf URL" if url == HOUSE else "Shared page" if url == TASTER else "Unconfirmed"
        )

    def stock(row):
        return row.get("stock", "unknown").replace("_", " ")

    rows = [
        ("SKU", selected.get("sku"), page.get("sku")),
        (
            "Price",
            "£" + selected["price"] if selected.get("price") else None,
            (page["price"] + " " + page["currency"])
            if page.get("price") and page.get("currency")
            else None,
        ),
        ("Availability", stock(selected), stock(page)),
        ("GTIN", selected.get("gtin"), page.get("gtin")),
        ("Product group", ucp.GROUP if selected else None, page.get("group")),
        (
            "Blend options",
            str(selected["options"]) if selected.get("options") else None,
            str(group.get("variants") or "") or None,
        ),
        (
            "Product link",
            link(selected.get("url")),
            "Shared page" if group.get("canonical") == "Shared page" else "Unconfirmed",
        ),
        (
            "Variant link",
            "Not returned"
            if selected and not selected["has_variant_url"]
            else link(selected.get("variant_url")),
            link(page.get("link")),
        ),
    ]
    return {
        **probe,
        "website_checked": state["checked"],
        "website": TASTER,
        "variant": HOUSE,
        "search": describe_search(probe),
        "selection": selection_note(probe),
        "destination": link_note(probe),
        "browser": visible_selection(state),
        "limits": LIMIT,
        "warnings": warnings,
        "rows": [[label, a or "Unconfirmed", b or "Unconfirmed"] for label, a, b in rows],
    }


def report(study):
    data = overview(study.merchant)
    title = "Commerce protocols"
    if not data:
        return {"title": title, "answer": "This connector covers UK Grind decaf pods only."}
    summary = [
        data["checked"][:10] + " · " + data["selection"],
        data["search"],
        data["destination"],
    ]
    if data["checks"]["selected"].get("blend") == "House Decaf":
        summary.extend(f"{label} · UCP {a} · website {b}" for label, a, b in data["rows"][:4])
        item = data["checks"]["selected"]
        if not item["names_decaf"]:
            summary.append(
                "The blend name specifies decaf. The description contains no decaf wording."
            )
        if item["plan"] == "Not required":
            summary.append("The selected variant does not require a selling plan.")
    summary.extend([*data["warnings"], data["browser"], LIMIT])
    return {"title": title, "answer": "\n".join(summary), "protocols": data}

"""Compare bounded public observations and operator-provided merchant exports."""

import csv
import io
import json
import re
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlsplit

from pydantic import StringConstraints

from gtm_lab.contracts import Value

from . import discoverability, intent, ucp
from . import merchant_pages as pages
from .commerce.links import offer_destinations
from .discovery import canonical, supported
from .experiments import landing as experiment
from .identity import gtin_key, listings, validate_gtin
from .merchant_pages import HOUSE, PAGES, SKUS, TASTER, TORRIE, landing

REFERENCE = Path(__file__).resolve().parents[3] / "data/examples/uk-merchant-pages.json"
BRANDS = {"grind": "Grind", "torrie": "Torrié"}
FIELDS = {"id", "title", "link", "price", "availability"}


Blend = Literal["House", "House Decaf", "Other blend", "Unclear"]


class Selection(Value):
    grind: Blend
    variant: Blend


class Action(Value):
    revision: str
    action: Literal[
        "landing",
        "scan",
        "import",
        "clear",
        "observe",
        "protocol",
        "experiment",
        "intent",
        "review_intent",
    ]
    review: intent.Review | None = None
    selection: Selection | None = None
    brand: Literal["grind", "torrie"] | None = None
    content: Annotated[str, StringConstraints(strip_whitespace=False, max_length=1_000_000)] = ""


def initial():
    return {**json.loads(REFERENCE.read_text()), "feeds": {}, "origin": "Public reference"}


def revision(state):
    return sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def clean_link(value):
    try:
        url = urlsplit(value)
        if url.fragment or any(
            k not in {"variant", "sku", "product_id", "id", "gclid"} and not k.startswith("utm_")
            for k, _ in parse_qsl(url.query, keep_blank_values=True)
        ):
            return ""
        return canonical(value)
    except ValueError:
        return ""


def feed_row(content, brand):
    """Find one offer by merchant SKU, exact destination or named blend on the shared URL."""
    if len(content.encode("utf8")) > 1_000_000 or "\x00" in content:
        raise ValueError("Use a UTF-8 CSV or TSV up to 1 MB.")
    content = content.removeprefix("\ufeff")
    reader = csv.reader(
        io.StringIO(content, newline=""),
        delimiter="\t" if "\t" in content.partition("\n")[0] else ",",
        strict=True,
    )
    selected = []
    ids = set()
    duplicates = set()
    total = 0
    try:
        header = [h.strip().lower() for h in next(reader, [])]
        if not FIELDS.issubset(header) or len(set(header)) != len(header) or len(header) > 100:
            raise ValueError("Include unique columns for id, title, link, price and availability.")
        for record in reader:
            if not record:
                continue
            total += 1
            if len(record) != len(header) or total > 5000:
                raise ValueError("Check column counts and limit the export to 5,000 rows.")
            row = dict(zip(header, (v.strip() for v in record), strict=True))
            sku = SKUS[brand]
            if row["id"] in ids:
                duplicates.add(row["id"])
            ids.add(row["id"])
            url = clean_link(row["link"])
            title = row["title"].casefold()
            if (
                sku in {row["id"], row.get("sku")}
                or url == (HOUSE if brand == "grind" else TORRIE)
                or (
                    brand == "grind"
                    and url == TASTER
                    and re.search(r"\bhouse (?:blend )?decaf\b", title)
                )
            ):
                selected.append((reader.line_num, row, url))
    except csv.Error as exc:
        raise ValueError("Check the quoting and field lengths in the export.") from exc
    if not selected:
        raise ValueError("No candidate for this offer. Check the brand, SKU and product link.")
    if len(selected) != 1 or selected[0][1]["id"] in duplicates:
        raise ValueError("Ambiguous offer or duplicate ID. Supply one row for the target variant.")
    return selected[0]


def auditable_page(state, key):
    page = state["pages"].get(key)
    if (
        key == "torrie"
        and page
        and not page.get("error")
        and state.get("origin") == "Project scan"
        and state.get("pack_check") != pages.PACK_CHECK_VERSION
    ):
        return {"error": "Recheck the Torrié page to verify the single-box offer"}
    return page


def compare_feed(content, brand, state):
    line, row, link = feed_row(content, brand)
    target = HOUSE if brand == "grind" else TORRIE
    page_key = next((key for key, url in PAGES.items() if url == link), None)
    # A recognized SKU still cannot authorize an arbitrary URL or another merchant's page.
    if page_key not in ({"grind", "variant"} if brand == "grind" else {"torrie"}):
        page_key = None
    page = auditable_page(state, page_key)
    title = row["title"].casefold()
    sku = row.get("sku", "")
    issues = []
    unknown = []
    if not page or page.get("error"):
        unknown.append(
            "Feed destination page unavailable" if page_key else "Feed destination not checked"
        )
        page = None
    expected_sku = page["sku"] if page else SKUS[brand]
    if not row["id"]:
        issues.append("Missing item ID")
    if sku and sku != expected_sku:
        issues.append("SKU differs")
    elif not sku and row["id"] != expected_sku:
        unknown.append("SKU not confirmed")
    if (row.get("brand") and row["brand"].casefold().replace("é", "e") != brand) or re.search(
        r"\b(vertuo|beans|ground coffee|"
        + ("torri[eé]|dark decaf" if brand == "grind" else "grind")
        + r")\b",
        title,
    ):
        issues.append("Check brand, blend or machine")
    if not re.search(
        r"\b" + (r"house (?:blend )?" if brand == "grind" else "") + r"decaf(?:feinated)?\b", title
    ):
        issues.append("Title does not identify the decaf blend")
    counts, multipack = pages.pack_evidence(title)
    if multipack or row.get("multipack", "") not in {"", "1"}:
        issues.append("Multipack differs from the single box")
    elif not counts:
        unknown.append("Check ten-pack size")
    elif counts != {10}:
        issues.append("Pack size differs")
    if link != target:
        issues.append(
            "Shared link omits House Decaf"
            if brand == "grind" and link == TASTER
            else "Unexpected destination"
        )
    if page and link == target and link != page["link"]:
        issues.append("Link differs from page offer")
    price = re.fullmatch(r"([0-9]{1,5}(?:\.[0-9]{1,2})?)\s+([A-Z]{3})", row["price"])
    if not price or price[2] != "GBP":
        issues.append("Use a GBP price such as 4.75 GBP")
    elif page:
        if not page["price"] or not page["currency"]:
            unknown.append("Page price unavailable")
        elif page["currency"] != "GBP" or f"{float(price[1]):.2f}" != page["price"]:
            issues.append("Price or currency differs")
    if page:
        if page["stock"] == "unknown":
            unknown.append("Page availability unknown")
        elif row["availability"].casefold().replace(" ", "_") != page["stock"]:
            issues.append("Availability differs")
    code = row.get("gtin", "")
    if not code:
        unknown.append("No feed GTIN")
    else:
        try:
            validate_gtin(code)
        except ValueError:
            issues.append("Invalid feed GTIN")
        else:
            if page and not page["gtin"].isdigit():
                unknown.append("No usable page GTIN to compare")
            elif page and gtin_key(code) != gtin_key(page["gtin"]):
                issues.append("GTIN differs")
    if brand == "grind" and not row.get("item_group_id"):
        unknown.append("No feed item group ID")
    # Never persist original identifiers, text, URLs or extra columns from an upload.
    return {
        "line": line,
        "page": page_key if page else None,
        "pack_check": pages.PACK_CHECK_VERSION,
        "issues": issues,
        "unknown": unknown,
        "at": datetime.now(UTC).isoformat(),
        "checked": state["checked"],
        "digest": sha256(content.encode()).hexdigest(),
    }


def update(state, action):
    if (
        action.action in {"landing", "scan"}
        and (state.get("variant_probe") or {}).get("state") == "restricted"
    ):
        raise ValueError("Public storefront checks paused. Arrange validation with the merchant.")
    if action.action in {"intent", "review_intent"}:
        if action.brand or action.content or action.selection:
            raise ValueError("Intent checks use only fixed research questions.")
        if action.action == "review_intent":
            return {**state, "intent_reviews": intent.record_review(state, action.review)}
        if action.review:
            raise ValueError("Review the task separately.")
        return {**state, "intent": intent.scan()}
    if action.review:
        raise ValueError("Unexpected intent review.")
    if action.action == "landing":
        if action.content or action.brand or action.selection:
            raise ValueError("Use only the two fixed Grind destinations.")
        run = experiment.collect()
        return {**state, "landing_result": experiment.analyse(run)}
    if action.action == "experiment":
        return {**state, "experiment": discoverability.scan()}
    if action.action == "protocol":
        return {**state, "protocol": ucp.scan()}
    if action.action == "observe":
        if not action.selection:
            raise ValueError("Record both visible blends.")
        return {
            **state,
            "browser": {
                **action.selection.model_dump(),
                "method": "Operator observation",
                "date": datetime.now(UTC).date().isoformat(),
            },
        }
    if action.action == "scan":
        latest = pages.scan()
        if all(p.get("error") for p in latest["pages"].values()):
            raise ValueError("No target offers could be verified. Previous evidence retained.")
        return {
            **state,
            **latest,
            "origin": "Project scan",
            "browser": None,
            "landing_result": None,
        }
    if not action.brand:
        raise ValueError("Choose a merchant.")
    feeds = state["feeds"].copy()
    if action.action == "import":
        feeds[action.brand] = compare_feed(action.content, action.brand, state)
    else:
        feeds.pop(action.brand, None)
    return {**state, "feeds": feeds}


def catalogue_agrees(offer, page):
    return (
        not offer["conflict"]
        and offer["pack"] == 10
        and offer["sku"] == page["sku"]
        and page["link"] in offer_destinations(offer)
        and page["currency"] == "GBP"
        and offer["price"] == "£" + page["price"]
        and (offer["availability"], page["stock"])
        in {("Order option", "in_stock"), ("Sold out", "out_of_stock")}
        and (
            not offer["gtin"]
            or not page["gtin"].isdigit()
            or gtin_key(offer["gtin"]) == gtin_key(page["gtin"])
        )
    )


def readiness(study):
    if not supported(study.data.brief):
        return None
    state = study.merchant
    checks = {**state["pages"], "torrie": auditable_page(state, "torrie")}
    warnings = []
    for key, label in (("grind", "Grind"), ("variant", "Grind variant"), ("torrie", "Torrié")):
        p = checks[key]
        if p.get("error"):
            warnings.append(f"{label} · {p['error']}")
            continue
        if p["currency"] != "GBP" or not p["price"] or p["stock"] != "in_stock":
            warnings.append(f"{label} · Recheck UK price and availability")
        if p["canonical"] in ("Other or conflicting", "Not observed"):
            warnings.append(f"{label} · Check the canonical link")
        if key != "variant" and not p["gtin"].isdigit():
            warnings.append(f"{label} · GTIN · {p['gtin']}")
    g, v = checks["grind"], checks["variant"]
    if (
        not g.get("error")
        and not v.get("error")
        and any(
            g[k] != v[k] for k in ("sku", "group", "link", "gtin", "price", "currency", "stock")
        )
    ):
        warnings.append("Grind · The shared and variant pages disagree on the offer")
    offers = [
        offer
        for offer in listings(study.board)
        if offer["blend"] == "House decaf" and {TASTER, HOUSE} & offer_destinations(offer)
    ]
    exact = [offer for offer in offers if HOUSE in offer_destinations(offer)]
    candidates, checked_page = (exact, v) if exact else (offers, g)
    if not candidates or checked_page.get("error"):
        warnings.append("Grind · No verified comparison with this project’s House Decaf listing")
    elif len(candidates) != 1 or not catalogue_agrees(candidates[0], checked_page):
        warnings.append("Grind · Resolve differences with the reviewed catalogue")
    feeds = {}
    for brand in BRANDS:
        feed = state["feeds"].get(brand)
        if not feed:
            feeds[brand] = {"status": "No export supplied"}
        elif feed["checked"] != state["checked"]:
            feeds[brand] = {"status": "Page check changed. Reimport the export.", "at": feed["at"]}
        elif "page" not in feed:
            feeds[brand] = {
                "status": "Destination check changed. Reimport the export.",
                "at": feed["at"],
            }
        elif feed.get("pack_check") != pages.PACK_CHECK_VERSION:
            feeds[brand] = {"status": "Pack check changed. Reimport the export.", "at": feed["at"]}
        else:
            feeds[brand] = {
                **feed,
                "status": "Differences found"
                if feed["issues"]
                else "Destination comparison unknown"
                if feed["page"] is None
                else "Partial agreement"
                if feed["unknown"]
                else "Checked fields agree",
            }
    return {
        **{
            k: v
            for k, v in state.items()
            if k not in {"protocol", "experiment", "intent", "intent_reviews"}
        },
        "pages": checks,
        "feeds": feeds,
        "urls": PAGES,
        "revision": revision(state),
        "catalogue": study.board.stamp,
        "summary": landing(state),
        "inspection": "Public checks paused. Review Experiment selection in Platforms & sources."
        if (state.get("variant_probe") or {}).get("state") == "restricted"
        else pages.visible_selection(state),
        "warnings": warnings,
    }


def report(study):
    data = readiness(study)
    title = "Merchant readiness"
    if not data:
        return {
            "title": title,
            "answer": "Select a UK Grind decaf pod campaign for this comparison.",
        }
    lines = [data["checked"][:10] + " · " + data["summary"], data["inspection"]]
    if probe := data.get("variant_probe"):
        lines.append("Variant landing check · " + probe["advice"])
    elif result := data.get("landing_result"):
        lines.append(experiment.summary(result))
    else:
        lines.append(
            "No controlled landing run in this project. Review the eight-visit protocol under Merchant readiness before running it."
        )
    for key, label in BRANDS.items():
        p = data["pages"][key]
        feed = data["feeds"][key]
        if not p.get("error"):
            lines.append(
                f"{label} · {p['schema']} · {p['sku']} · {p['price']} {p['currency']} · {p['stock'].replace('_', ' ')}."
            )
        lines.append(
            f"{label} feed · "
            + " · ".join([feed["status"], *feed.get("issues", []), *feed.get("unknown", [])])
        )
    lines.extend(data["warnings"])
    lines.append("These checks cannot confirm checkout, platform ingestion or ranking.")
    return {"title": title, "answer": "\n".join(lines), "merchant": data}

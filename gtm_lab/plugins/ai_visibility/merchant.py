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

from . import merchant_pages as pages
from .discovery import canonical, supported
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
    action: Literal["scan", "import", "clear", "observe"]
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


def compare_feed(content, brand, state):
    page = state["pages"][brand]
    if page.get("error"):
        raise ValueError("Refresh the product page before comparing this export.")
    line, row, link = feed_row(content, brand)
    target = HOUSE if brand == "grind" else TORRIE
    title = row["title"].casefold()
    sku = row.get("sku", "")
    issues = []
    unknown = []
    if not row["id"]:
        issues.append("Missing item ID")
    if sku and sku != page["sku"]:
        issues.append("SKU differs")
    elif not sku and row["id"] != page["sku"]:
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
    counts = re.findall(r"\b(\d+)[ -]*(?:pods?|capsules?|pack)\b|\bpack of (\d+)\b", title)
    if not counts:
        unknown.append("Check ten-pack size")
    elif any((a or b) != "10" for a, b in counts):
        issues.append("Pack size differs")
    if link != target:
        issues.append(
            "Shared link omits House Decaf"
            if brand == "grind" and link == TASTER
            else "Unexpected destination"
        )
    if link != page["link"] and link == target:
        issues.append("Link differs from page offer")
    price = re.fullmatch(r"([0-9]{1,5}(?:\.[0-9]{1,2})?)\s+([A-Z]{3})", row["price"])
    if not price or price[2] != "GBP":
        issues.append("Use a GBP price such as 4.75 GBP")
    elif not page["price"] or not page["currency"]:
        unknown.append("Page price unavailable")
    elif page["currency"] != "GBP" or f"{float(price[1]):.2f}" != page["price"]:
        issues.append("Price or currency differs")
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
            if not page["gtin"].isdigit():
                unknown.append("No usable page GTIN to compare")
            elif gtin_key(code) != gtin_key(page["gtin"]):
                issues.append("GTIN differs")
    if brand == "grind" and not row.get("item_group_id"):
        unknown.append("No feed item group ID")
    # Never persist original identifiers, text, URLs or extra columns from an upload.
    return {
        "line": line,
        "issues": issues,
        "unknown": unknown,
        "at": datetime.now(UTC).isoformat(),
        "checked": state["checked"],
        "digest": sha256(content.encode()).hexdigest(),
    }


def update(state, action):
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
        return {**state, **latest, "origin": "Project scan", "browser": None}
    if not action.brand:
        raise ValueError("Choose a merchant.")
    feeds = state["feeds"].copy()
    if action.action == "import":
        feeds[action.brand] = compare_feed(action.content, action.brand, state)
    else:
        feeds.pop(action.brand, None)
    return {**state, "feeds": feeds}


def readiness(study):
    if not supported(study.data.brief):
        return None
    state = study.merchant
    checks = state["pages"]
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
    direct = [
        i for i in listings(study.board) if i["url"] == TASTER and i["blend"] == "House decaf"
    ]
    if direct and not g.get("error"):
        d = direct[0]
        if (
            d["conflict"]
            or d["pack"] != 10
            or d["sku"] != g["sku"]
            or d["variant_url"] != g["link"]
            or d["price"] != "£" + g["price"]
            or (d["availability"], g["stock"])
            not in {("Order option", "in_stock"), ("Sold out", "out_of_stock")}
            or (d["gtin"] and g["gtin"].isdigit() and gtin_key(d["gtin"]) != gtin_key(g["gtin"]))
        ):
            warnings.append("Grind · Resolve differences with the reviewed catalogue")
    else:
        warnings.append("Grind · No verified comparison with this project’s House Decaf listing")
    feeds = {}
    for brand in BRANDS:
        feed = state["feeds"].get(brand)
        if not feed:
            feeds[brand] = {"status": "No export supplied"}
        elif feed["checked"] != state["checked"]:
            feeds[brand] = {"status": "Page check changed. Reimport the export.", "at": feed["at"]}
        else:
            feeds[brand] = {
                **feed,
                "status": "Differences found"
                if feed["issues"]
                else "Partial agreement"
                if feed["unknown"]
                else "Checked fields agree",
            }
    return {
        **state,
        "feeds": feeds,
        "urls": PAGES,
        "revision": revision(state),
        "catalogue": study.board.stamp,
        "summary": landing(state),
        "inspection": pages.visible_selection(state),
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

"""Resolve reviewed offers within one UK Grind decaf pod campaign."""

import re
from hashlib import sha256
from typing import Literal

from pydantic import Field, field_validator

from gtm_lab.contracts import Value


def validate_gtin(value: str) -> str:
    """Validate the GS1 check digit without converting an identifier to a number."""
    if not value:
        return ""
    if (
        len(value) not in (8, 12, 13, 14)
        or not re.fullmatch("[0-9]+", value)
        or not value.strip("0")
    ):
        raise ValueError("Use a GTIN with 8, 12, 13 or 14 digits.")
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(reversed(value)))
    if total % 10:
        raise ValueError("Check the barcode. The final digit does not match.")
    return value


def gtin_key(value):
    return value.zfill(14) if value else ""


def conflicting_gtins(codes):
    return len({gtin_key(code) for code in codes if code}) > 1


class Variant(Value):
    blend: Literal["House decaf", "Dark decaf", "Unknown"]
    gtin: str = ""
    sku: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,48}$")
    _barcode = field_validator("gtin")(validate_gtin)


class Pair(Value):
    revision: str
    left: str
    right: str


def listings(board):
    rows = []
    for page in board.pages:
        f = page.finding
        if not f or f.kind not in ("Brand", "Retailer") or f.match == "Different product":
            continue
        variants = f.variants or [Variant(blend="Unknown")]
        check = page.successful_check
        for variant in variants:
            blend = variant.blend
            row_id = sha256(f"{page.url}\n{blend}".encode()).hexdigest()[:16]
            variant_url = ""
            if check and variant.sku:
                ids = {
                    o.selector
                    for o in check.offers
                    if o.selector and o.sku == variant.sku and o.pack == f.pack and o.blend == blend
                }
                if len(ids) == 1:
                    variant_url = page.url + "?variant=" + ids.pop()
            codes = set()
            if check and check.at > f.checked:
                if len(variants) == 1:
                    codes.update(check.barcodes)
                for offer in check.offers:
                    if (
                        offer.gtin
                        and offer.blend == blend
                        and variant.sku
                        and offer.sku == variant.sku
                    ):
                        codes.add(offer.gtin)
            conflict = conflicting_gtins([variant.gtin, *codes])
            rows.append(
                {
                    "id": row_id,
                    "label": page.label,
                    "url": page.url,
                    "variant_url": variant_url,
                    "kind": f.kind,
                    "blend": blend,
                    "pack": f.pack,
                    "gtin": variant.gtin,
                    "sku": variant.sku,
                    "observed": sorted(codes),
                    "conflict": conflict,
                    "price": f.price,
                    "availability": f.availability,
                    "one_off": f.one_off,
                    "one_off_price": f.one_off_price,
                    "note": f.note,
                    "reviewer": f.reviewer,
                    "checked": f.checked,
                }
            )
    rows = deduplicate_variant_pages(board, rows)
    # Do not let a generic listing bridge two contradictory reviewed variants.
    groups = {}
    for row in rows:
        row["product_id"] = None
        keys = {gtin_key(code) for code in (row["gtin"], row.get("base_gtin")) if code}
        for key in keys:
            groups.setdefault(key, []).append(row)
    for key, group in groups.items():
        blends = {r["blend"] for r in group if r["blend"] != "Unknown"}
        packs = {r["pack"] for r in group if r["pack"]}
        ambiguous = len(blends) > 1 or len(packs) > 1 or any(r["conflict"] for r in group)
        for row in group:
            row["conflict"] = ambiguous
            if not ambiguous and row["pack"]:
                row["product_id"] = "gtin:" + key
    return sorted(rows, key=lambda r: r["kind"] != "Retailer")


def variant_listings(board):
    """Expose parent and selector consistently after a separately reviewed exact URL wins."""
    for item in listings(board):
        if item.get("base_url"):
            yield {**item, "url": item["base_url"], "variant_url": item["url"]}
        else:
            yield item


def deduplicate_variant_pages(board, rows):
    """Keep the exact URL review and combine barcode evidence for the same variant."""
    reviewed_urls = {page.url for page in board.pages if page.finding}
    by_url = {}
    for row in rows:
        by_url.setdefault(row["url"], []).append(row)

    duplicates = set()
    for row in rows:
        url = row["variant_url"]
        if url not in reviewed_urls:
            continue
        row["variant_url"] = ""
        for exact in by_url.get(url, []):
            if row["kind"] == exact["kind"] == "Brand" and all(
                row[k] == exact[k] for k in ("sku", "blend", "pack")
            ):
                exact["base_url"] = row["url"]
                if row["gtin"]:
                    exact["base_gtin"] = row["gtin"]
                    if not exact["gtin"]:
                        exact["gtin"] = row["gtin"]
                exact["observed"] = sorted(set(exact["observed"]) | set(row["observed"]))
                exact["conflict"] = (
                    row["conflict"]
                    or exact["conflict"]
                    or conflicting_gtins([exact["gtin"], row["gtin"], *exact["observed"]])
                )
                duplicates.add(row["id"])
                break
    return [row for row in rows if row["id"] not in duplicates]


def compare(a, b):
    if a["id"] == b["id"]:
        raise ValueError("Select two different listings or variants.")
    blends = "Unknown" not in (a["blend"], b["blend"])
    packs = bool(a["pack"] and b["pack"])
    codes = bool(a["gtin"] and b["gtin"])
    same_code = codes and gtin_key(a["gtin"]) == gtin_key(b["gtin"])
    differences = []
    if blends and a["blend"] != b["blend"]:
        differences.append("blend")
    if packs and a["pack"] != b["pack"]:
        differences.append("pack size")

    if a["conflict"] or b["conflict"] or (same_code and differences):
        state = "conflict"
        title = "Conflicting evidence"
        reason = (
            "The barcode evidence conflicts with "
            + (
                " and ".join(differences)
                if same_code and differences
                else "other evidence in this campaign"
            )
            + "."
        )
        action = "Keep the listings separate. Check the packaging and correct the source review."
    elif differences or (codes and not same_code):
        state = "different"
        title = "Different retail items"
        if codes and not same_code:
            differences.append("barcode")
        reason = "The listings differ in " + " and ".join(differences) + "."
        action = "Keep separate product records. Report each offer against its own variant."
    elif same_code and packs:
        state = "match"
        title = "Same retail item"
        reason = "Both reviewed barcodes identify the same trade item, with matching pack counts and no conflicting blend evidence."
        action = "Count the product once. Keep the sellers, prices and order status separate."
    else:
        state = "unresolved"
        title = "Possible match"
        reason = (
            "Both pages list " + str(a["pack"]) + " pods."
            if packs
            else "The pack count is incomplete."
        )
        if blends:
            reason += " Both identify the same blend."
        else:
            reason += " At least one blend is unspecified."
        if not codes:
            reason += " A shared barcode has not been verified."
        missing = [row["label"] for row in (a, b) if not row["gtin"]]
        action = (
            "Check the barcode on " + " and ".join(missing) + " against the exact pack."
            if missing
            else "Confirm both pack counts."
        ) + " Keep these offers separate until resolved."
    return {
        "state": state,
        "title": title,
        "reason": reason,
        "action": action,
        "left": a,
        "right": b,
    }


def selected_pair(rows, selection):
    by_id = {r["id"]: r for r in rows}
    if selection.left not in by_id or selection.right not in by_id:
        raise ValueError("Select listings from this project.")
    return compare(by_id[selection.left], by_id[selection.right])


def inventory(board):
    rows = listings(board)
    return {"items": rows, "comparison": compare(*rows[:2]) if len(rows) >= 2 else None}


def resolution_report(board, question, enabled):
    rows = listings(board) if enabled else []
    if len(rows) < 2:
        return {
            "title": "Product matching",
            "answer": "Review at least two seller listings or variants in the UK Grind decaf pod campaign before comparing.",
        }
    q = question.casefold()
    # Prefer named merchants. Letterbox and bulk pages expose distinct blend choices.
    named = [r for r in rows if r["label"].casefold() in q]
    sizes = {int(n) for n in re.findall(r"\b(\d+)[ -]?(?:pods?|packs?|counts?)\b", q)}
    blends = [k for k in ("house", "dark") if re.search(r"\b" + k + r"\b", q)]
    candidates = named or rows
    if sizes and len(named) != 2:
        candidates = [r for r in candidates if r["pack"] in sizes]
    if blends and len(named) != 2:
        candidates = [r for r in candidates if r["blend"].split()[0].casefold() in blends]
    if "first two" in q and not named:
        candidates = rows[:2]
    if len(candidates) != 2:
        return {
            "sources": [
                {
                    "label": r["label"],
                    "url": r["url"],
                    "id": r["id"],
                    "claim": f"{r['blend']} · {r['pack'] or 'unknown count'} pods · GTIN {r['gtin'] or 'unverified'}",
                }
                for r in rows
            ],
            "title": "Choose two variants",
            "answer": "Open Product matching to choose the two specific pages, blends and pack sizes. The request does not identify a unique pair.",
        }
    a, b = candidates
    verdict = compare(a, b)

    def describe(row):
        size = str(row["pack"]) + " pods" if row["pack"] else "pack unknown"
        return f"{row['label']} · {row['blend']} · {size} · GTIN {row['gtin'] or 'unverified'}"

    return {
        "title": verdict["title"],
        "answer": "\n".join([describe(a), describe(b), verdict["reason"], verdict["action"]]),
        "comparison": verdict,
        "sources": [
            {
                "id": r["id"],
                "url": r["url"],
                "label": r["label"],
                "claim": r["checked"][:10] + " · " + r["note"],
            }
            for r in (a, b)
        ],
    }

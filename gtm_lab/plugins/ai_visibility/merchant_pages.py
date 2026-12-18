"""Narrow, read-only public representation checks for the two UK ten-packs."""

import json
import re
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPException
from urllib.parse import urljoin, urlsplit

from . import uk_scan
from .identity import validate_gtin

TORRIE = "https://www.torriecoffee.co.uk/products/decaf-biodegradable-nespresso-pods"
TASTER = "https://grind.co.uk/products/taster-pack-pods"
HOUSE = TASTER + "?variant=40922412449849"
DARK = TASTER + "?variant=41179960999993"
PAGES = {"grind": TASTER, "variant": HOUSE, "torrie": TORRIE}
SKUS = {"grind": "PODTRIAL-D", "torrie": "WKB-250767"}
PACK_CHECK_VERSION = 3
PACK_SEPARATOR = r"[\s‐‑-]"
PACK_UNIT = (
    rf"(?:(?:home{PACK_SEPARATOR}+)?compostable{PACK_SEPARATOR}+)?(?:pods?|capsules?|packs?)"
)
MULTIPACK = re.compile(
    rf"\b(\d{{1,5}})\s*(?:[x×]|-?(?:boxes?|packs?)\s+of)\s*(\d{{1,5}}){PACK_SEPARATOR}*{PACK_UNIT}\b"
    rf"|\b(\d{{1,5}}){PACK_SEPARATOR}*{PACK_UNIT}\s*[x×]\s*(\d{{1,5}})\b",
    re.IGNORECASE,
)
BOX_COUNT = re.compile(
    r"\b([0-9]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
    rf"{PACK_SEPARATOR}+(?:\d{{1,5}}{PACK_SEPARATOR}*{PACK_UNIT}{PACK_SEPARATOR}+)?box(?:es)?\b",
    re.IGNORECASE,
)
FLIGHT_PUSH = re.compile(r"\s*self\.__next_f\.push\((\[.*\])\);?\s*", re.DOTALL)
# React Flight uses a hex row ID and an optional tag. These tags use a byte length
# instead of a newline to delimit the payload.
FLIGHT_ROW = re.compile(rb"[0-9a-f]+:([TAOobUSsLlGgMmV])?")
FLIGHT_LENGTH = re.compile(rb"([0-9a-f]{1,8}),")
STATES = {
    "InStock": "in_stock",
    "OutOfStock": "out_of_stock",
    "SoldOut": "out_of_stock",
    "PreOrder": "preorder",
    "BackOrder": "backorder",
}


class Document(uk_scan.Extract):
    def __init__(self):
        super().__init__()
        self.relations = {"canonical": set(), "buy": set(), "ucp": set()}
        self.product_segments = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not self.skip:
            self.in_script = True
        if tag == "link" and not self.skip:
            a = dict(attrs)
            for rel in (a.get("rel") or "").lower().split():
                if rel in self.relations and a.get("href"):
                    self.relations[rel].add(a["href"])
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False
        super().handle_endtag(tag)

    def handle_data(self, data):
        if self.in_script and data.lstrip().startswith("self.__next_f.push("):
            self.product_segments.append(data)
        super().handle_data(data)


def objects(value):
    items = value if isinstance(value, list) else [value]
    return [x for x in items[:100] if isinstance(x, dict)]


def nodes(schemas):
    for raw in schemas[:20]:
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        for node in objects(data):
            yield from objects(node.get("@graph", node))


def brand_of(node):
    brand = node.get("brand")
    if isinstance(brand, dict):
        brand = brand.get("name")
    return str(brand).casefold().replace("é", "e")


def pack_evidence(text):
    bundles = MULTIPACK.findall(text)
    counts = {int(size_first or size_last) for _, size_last, size_first, _ in bundles}
    counts.update(
        int(before or after)
        for before, after in re.findall(
            rf"\b(\d{{1,5}}){PACK_SEPARATOR}*{PACK_UNIT}\b|\bpack of (\d{{1,5}})\b",
            MULTIPACK.sub("", text),
            re.IGNORECASE,
        )
    )
    multiple_boxes = any(
        count.casefold().lstrip("0") not in {"1", "one"} for count in BOX_COUNT.findall(text)
    )
    return counts, multiple_boxes or any(int(first or last) != 1 for first, _, _, last in bundles)


def flight_data(scripts):
    chunks = []
    for script in scripts:
        segment = FLIGHT_PUSH.fullmatch(script)
        if not segment:
            continue
        try:
            event = json.loads(segment[1])
            if len(event) != 2 or not isinstance(event[1], str):
                continue
            if event[0] == 1:
                chunks.append(event[1].encode("utf-8"))
            elif event[0] == 3:
                chunks.append(b64decode(event[1], validate=True))
        except (ValueError, RecursionError):
            continue
    return b"".join(chunks)


def flight_models(data):
    position = 0
    while position < len(data):
        header = FLIGHT_ROW.match(data, position)
        if not header:
            raise ValueError("Invalid Flight row header")
        start = header.end()
        if header[1]:
            length = FLIGHT_LENGTH.match(data, start)
            if not length:
                raise ValueError("Invalid Flight row length")
            position = length.end() + int(length[1], 16)
            if position > len(data):
                raise ValueError("Incomplete byte-framed Flight row")
            continue

        end = data.find(b"\n", start)
        if end == -1:
            raise ValueError("Incomplete newline-framed Flight row")
        if data.startswith(b"{", start):
            yield json.loads(data[start:end])
        position = end + 1


def torrie_is_single_box(doc, item):
    counts = set()
    for field in ("name", "description"):
        sizes, multipack = pack_evidence(str(item.get(field, "")))
        if multipack:
            return False
        counts.update(sizes)

    # Accept storefront data only for the selected product's slug, SKU and name.
    slug = urlsplit(TORRIE).path.rsplit("/", 1)[-1]
    try:
        for product in flight_models(flight_data(doc.product_segments)):
            size = product.get("pack_size")
            if (
                product.get("slug") == slug
                and product.get("linnworks_sku") == item["sku"]
                and product.get("name") == item["name"]
                and product.get("pack_unit") in ("pods", "capsules")
                and isinstance(size, int)
            ):
                counts.add(size)
    except (ValueError, RecursionError):
        return False
    return counts == {10}


def identify(doc, brand, *, sku=None, blend="House"):
    """Reject ambiguous offers, recommendations, wrong blends and foreign destinations."""
    matches = []
    for node in nodes(doc.schemas):
        if brand_of(node) != brand:
            continue
        if brand == "grind":
            if node.get("@type") != "ProductGroup" or node.get("url") != TASTER:
                continue
            products = objects(node.get("hasVariant"))
        else:
            products = [node]
        for item in products:
            if item.get("@type") != "Product" or item.get("sku") != (sku or SKUS[brand]):
                continue
            matches.append((node, products, item))
    if len(matches) != 1:
        return None
    node, products, item = matches[0]
    offers = objects(item.get("offers"))
    if len(offers) != 1 or offers[0].get("@type") != "Offer":
        return None
    offer = offers[0]
    name = str(item.get("name", "")).casefold()
    if brand == "grind":
        if (
            uk_scan.variant_identity(TASTER, node, item, offer).get("pack") != 10
            or not re.fullmatch(
                rf"10 pods?(?: box)?\s*[-–]\s*{re.escape(blend.casefold())} decaf", name
            )
            or sum(p.get("url") == item["url"] for p in products) != 1
            or ("brand" in item and brand_of(item) != brand)
            or (
                "inProductGroupWithID" in item
                and item["inProductGroupWithID"] != node.get("productGroupID")
            )
        ):
            return None
    elif (
        offer.get("url") != TORRIE
        or item.get("url", TORRIE) != TORRIE
        or not re.search(r"\bdecaf(?:feinated)?\b", name)
        or "pods" not in name
        or "vertuo" in name
        or not torrie_is_single_box(doc, item)
    ):
        return None
    return node, products, item, offer


def barcode(item):
    keys = ["gtin", "gtin8", "gtin12", "gtin13", "gtin14"]
    values = set()
    for key in keys:
        if key in item:
            value = item[key]
            if (
                not isinstance(value, str)
                or not value
                or (key != "gtin" and len(value) != int(key[4:]))
            ):
                return (
                    "Leading apostrophe"
                    if isinstance(value, str) and value.startswith("'")
                    else "Invalid format"
                )
            try:
                values.add(validate_gtin(value))
            except ValueError:
                return "Invalid format"
    return next(iter(values)) if len(values) == 1 else "Conflicting" if values else "Not observed"


def buy_target(doc, products):
    links = doc.relations["buy"]
    if not links:
        return "Not observed"
    if len(links) == 1:
        match = re.fullmatch(r"/buy/(\d{1,24}):1(?:\?.*)?", next(iter(links)))
        if match:
            variants = [
                p
                for p in products
                if p.get("url") == TASTER + "?variant=" + match[1] and p.get("@type") == "Product"
            ]
            if len(variants) == 1:
                v = variants[0]
                if v.get("sku") == SKUS["grind"]:
                    return "House Decaf · PODTRIAL-D"
                if v.get("sku") == "PODTRIAL-H" and v.get("name") == "10 Pod Box - House":
                    return "House · PODTRIAL-H"
                return "Other variant"
    return "Unresolved"


def inspect(key, html):
    if len(html) > uk_scan.SIZE:
        return {"error": "Response exceeds page budget"}
    doc = Document()
    doc.feed(html)
    doc.close()
    brand = "torrie" if key == "torrie" else "grind"
    canonical = {urljoin(PAGES[key], link) for link in doc.relations["canonical"]}
    result = {
        "digest": sha256(html.encode()).hexdigest(),
        "canonical": "Shared page"
        if brand == "grind" and canonical == {TASTER}
        else "Self"
        if canonical == {PAGES[key]}
        else "Other or conflicting"
        if canonical
        else "Not observed",
        "ucp": "/.well-known/ucp" in doc.relations["ucp"],
    }
    selected = identify(doc, brand)
    if not selected:
        return {**result, "error": "No unique matching product and offer"}
    group, products, item, offer = selected
    price = str(offer.get("price", ""))
    currency = str(offer.get("priceCurrency", ""))
    group_id = str(group.get("productGroupID", ""))
    return {
        **result,
        "schema": group["@type"],
        "variants": len(products),
        "group": group_id if re.fullmatch(r"[\w-]{1,48}", group_id, re.ASCII) else "",
        "sku": SKUS[brand],
        "gtin": barcode(item),
        "link": offer["url"],
        "price": f"{float(price):.2f}"
        if re.fullmatch(r"\d{1,5}(?:\.\d{1,2})?", price, re.ASCII)
        else "",
        "currency": currency if re.fullmatch("[A-Z]{3}", currency) else "",
        "stock": STATES.get(
            str(offer.get("availability", ""))
            .removeprefix("https://schema.org/")
            .removeprefix("http://schema.org/"),
            "unknown",
        ),
        "buy": buy_target(doc, products)
        if brand == "grind"
        else "Unresolved"
        if doc.relations["buy"]
        else "Not observed",
    }


def fetch_page(key):
    try:
        return inspect(key, uk_scan.fetch(PAGES[key], merchant=True))
    except (OSError, HTTPException, ValueError, AssertionError, RecursionError):
        return {"error": "Page unavailable or unreadable"}


def scan():
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(zip(PAGES, pool.map(fetch_page, PAGES), strict=True))
    return {
        "checked": datetime.now(UTC).isoformat(),
        "pages": results,
        "pack_check": PACK_CHECK_VERSION,
    }


def landing(state):
    g, v = (state["pages"][k] for k in ("grind", "variant"))
    if g.get("error") or v.get("error"):
        return "Recheck both Grind URLs before comparing purchase links."
    if g["link"] != HOUSE or v["link"] != HOUSE:
        return "The advertised variant URL differs from the House Decaf URL under test. Recheck the SKU and link."
    if g["buy"] == "House · PODTRIAL-H" and v["buy"] == "House Decaf · PODTRIAL-D":
        return "Both Grind pages list House Decaf. The shared page’s HTML buy link targets regular House. The variant page’s buy link targets House Decaf."
    if g["buy"] == v["buy"] == "House Decaf · PODTRIAL-D":
        return "Both HTML buy links target House Decaf. The proposed difference was not observed."
    return "The HTML links do not establish the expected change from House to House Decaf. Inspect both destinations."


def visible_selection(state):
    pair = state.get("browser")
    if not pair:
        return "Check the visible blend on both pages in fresh browser sessions before proposing a feed edit."
    detail = f"{pair['date']} · {pair['method']}. The shared page showed {pair['grind']}. The variant page showed {pair['variant']}."
    if "Unclear" in (pair["grind"], pair["variant"]):
        return detail + " Repeat the check before making a recommendation."
    if pair["variant"] != "House Decaf":
        return (
            detail
            + " Reproduce the mismatch in clean sessions and check the storefront’s blend selector before changing a feed."
        )
    if pair["grind"] == "House Decaf":
        return detail + " No difference in visible selection in this pair."
    return detail + " Repeat in clean sessions before testing discoverability."

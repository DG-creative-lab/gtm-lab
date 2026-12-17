"""Read a UK retail search page, then independently inspect selected public listings."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from urllib.parse import urlencode, urljoin

from .. import uk_scan

SITE = "https://www.waitrose.com"
MAX_SEARCHES = 3
MAX_PAGES = 12
MAX_RESULTS = 40
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, InvalidOperation)


def search_url(query):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 ]{0,59}", query):
        raise ValueError("Use short plain product terms.")
    return SITE + "/ecom/shop/search?" + urlencode({"searchTerm": query})


def parse(html):
    doc = uk_scan.Extract()
    doc.feed(html)
    if len(doc.product_data) != 1:
        raise ValueError("No unique listing payload")
    return doc, json.loads(doc.product_data[0])["props"]["pageProps"]


def listings(html):
    doc, props = parse(html)
    products = props["response"]["products"]
    found = {}
    for href in doc.links:
        url = urljoin(SITE, href)
        if not url.startswith(SITE + "/ecom/products/") or not uk_scan.permitted(url):
            continue
        sku = url.rsplit("/", 1)[1]
        p = products.get(sku.split("-")[0])
        if not p or p.get("id") != sku or sku in found:
            continue
        found[sku] = {
            "id": sku,
            "name": p["name"][:120],
            "url": url,
            "size": p.get("weights", {}).get("sizeDescription", "")[:30],
            "price": p.get("pricing", {}).get("displayPrice", "")[:25],
        }
        if len(found) >= MAX_RESULTS:
            break
    return found


def pence(price):
    value = Decimal(str(price)) * 100
    if not value.is_finite() or not 0 < value <= 1_000_000 or value != value.to_integral_value():
        raise ValueError("Bad amount")
    return int(value)


def detail(hit, html):
    doc, props = parse(html)
    product = props["product"]
    sku = hit["id"]
    if product["id"] != sku or product["lineNumber"] != sku.split("-")[0]:
        raise ValueError("Wrong listing")
    schemas = [json.loads(s) for s in doc.schemas]
    (schema,) = [
        s
        for s in schemas
        if isinstance(s, dict)
        and s.get("@type") == "Product"
        and str(s.get("mpn")) == product["lineNumber"]
    ]
    offer = schema["offers"]
    price = product["pricing"]
    sale = price["currentSaleUnitRetailPrice"]
    amount = pence(offer["price"])
    display = f"£{amount / 100:.2f}" if amount >= 100 else f"{amount}p"
    issues = []
    if product["name"] != schema["name"] or product["name"] != hit["name"]:
        issues.append("Name conflict")
    if offer["priceCurrency"] != "GBP" or sale["price"]["currencyCode"] != "GBP":
        issues.append("Check currency")
    if (
        price.get("displayPriceEstimated")
        or pence(sale["price"]["amount"]) != amount
        or price["displayPrice"] != display
        or (hit["price"] and hit["price"] != display)
    ):
        issues.append("Price conflict")
    if sale["quantity"] != {"quantity": 1, "uom": "C62"}:
        issues.append("Check single purchase")
    if hit["size"] and hit["size"] != product["size"]:
        issues.append("Size conflict")
    if offer["availability"] not in ("http://schema.org/InStock", "https://schema.org/InStock"):
        issues.append("Stock unconfirmed")
    contents = product.get("contents") or {}
    ingredients = re.sub(r"<[^>]*>", "", contents.get("ingredients") or "")
    return {
        "ingredients": " ".join(ingredients.split())[:150],
        "description": str(contents.get("bopStatutoryDescription") or "")[:130],
        "id": sku,
        "url": hit["url"],
        "name": product["name"][:120],
        "size": product["size"][:30],
        "pence": amount,
        "category": [c["name"][:60] for c in product["categories"][-3:]],
        "summary": product.get("summary", "")[:180],
        "storage": product.get("storageInstruction", "")[:90],
        "stock": offer["availability"].rsplit("/", 1)[-1][:32],
        "issues": issues,
        "digest": sha256(html.encode()).hexdigest(),
    }


class Session:
    """Only search results confer permission to read a product. Charge attempts before I/O."""

    def __init__(self, search_reader=uk_scan._read_html, page_reader=uk_scan.fetch):
        self.search_reader = search_reader
        self.page_reader = page_reader
        self.searches = []
        self.hits = {}
        self.pages = {}
        self.inspections = []

    def search_products(self, query: str) -> dict:
        """Search Waitrose UK by simple unbranded product terms. Returns listing IDs, sizes and prices."""
        if len(self.searches) >= MAX_SEARCHES:
            return {"error": "Search limit reached"}
        event = {"query": query[:60], "ids": []}
        self.searches.append(event)
        try:
            html = self.search_reader(search_url(query))
            results = listings(html)
        except ERRORS:
            event["error"] = "Search unavailable or invalid terms"
            return event
        event.update(ids=list(results), digest=sha256(html.encode()).hexdigest())
        for sku, item in results.items():
            self.hits.setdefault(sku, item)
        return {
            "results": [{k: v for k, v in item.items() if k != "url"} for item in results.values()],
            "remaining_searches": MAX_SEARCHES - len(self.searches),
        }

    def _inspect(self, sku):
        hit = self.hits[sku]
        try:
            return detail(hit, self.page_reader(hit["url"]))
        except ERRORS:
            return {
                "id": sku,
                "url": hit["url"],
                "issues": ["Listing unavailable or conflicting identity"],
            }

    def inspect_products(self, ids: list[str]) -> dict:
        """Read primary pages for a batch of returned listing IDs. Twelve distinct pages in total."""
        if len(ids) > MAX_PAGES or not ids or any(i not in self.hits for i in ids):
            return {"error": "Choose 1–12 listing IDs from your search results."}
        requested = list(dict.fromkeys(ids))
        fresh = [i for i in requested if i not in self.pages]
        if len(fresh) + len(self.pages) > MAX_PAGES:
            return {
                "error": "Exceeds remaining page budget",
                "remaining": MAX_PAGES - len(self.pages),
            }
        self.inspections.append(requested)
        with ThreadPoolExecutor(max_workers=3) as pool:
            for sku, record in zip(fresh, pool.map(self._inspect, fresh), strict=True):
                self.pages[sku] = record
        return {
            "listings": [
                {k: v for k, v in self.pages[i].items() if k not in ("url", "digest")}
                for i in requested
            ],
            "remaining": MAX_PAGES - len(self.pages),
        }

"""Read a UK retail search page, then independently inspect selected public listings."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin

from gtm_lab.plugins.ai_visibility import uk_scan

SITE = "https://www.waitrose.com"
MAX_SEARCHES = 3
MAX_PAGES = 12
MAX_RESULTS = 40
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, InvalidOperation)


def validate_query(query):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 ]{0,59}", query):
        raise ValueError("Use short plain product terms.")


def search_url(query):
    validate_query(query)
    return SITE + "/ecom/shop/search?" + urlencode({"searchTerm": query})


def parse(html):
    doc = uk_scan.Extract()
    doc.feed(html)
    if len(doc.product_data) != 1:
        raise ValueError("No unique listing payload")
    return doc, json.loads(doc.product_data[0])["props"]["pageProps"]


def search_payload(doc, html):
    """Parse the two server-rendered layouts without evaluating storefront JavaScript."""
    legacy = re.findall(
        r"""<script\b[^>]*>\s*window\.__PRELOADED_STATE__\s*=\s*JSON\.parse\('(.*?)'\);?\s*</script>""",
        html,
        re.DOTALL,
    )
    if len(doc.product_data) + len(legacy) != 1:
        raise ValueError("No unique search state")
    if legacy:
        # Undo only the extra JS string quoting. JSON decoding handles the inner escapes.
        state = json.loads(re.sub(r"\\(['\\])", r"\1", legacy[0]))
        grid = state["searchAndBrowse"]
        term = grid["request"]["body"]["customerSearchRequest"]["queryParams"]["searchTerm"]
        return (
            state["entities"]["products"],
            {row["searchProduct"] for row in grid["products"] if "searchProduct" in row},
            term,
        )
    response = json.loads(doc.product_data[0])["props"]["pageProps"]["response"]
    products = response["products"]
    allowed = {
        item["lineNumber"]
        for group in response["content"]
        for component in group.get("childComponents", [])
        if component["resourceType"].endswith("/customersearchgrid")
        for item in component["childComponents"]
        if "lineNumber" in item
    }
    return products, allowed, response["criteria"]["searchTerm"]


def listings(html, query=None):
    doc = uk_scan.Extract()
    doc.feed(html)
    products, allowed, term = search_payload(doc, html)
    if query and term.casefold().strip() != query.casefold().strip():
        raise ValueError("Wrong search")
    found = {}
    for href in doc.links:
        url = urljoin(SITE, href)
        if not url.startswith(SITE + "/ecom/products/") or not uk_scan.permitted(url):
            continue
        sku = url.rsplit("/", 1)[1]
        p = products.get(sku.split("-")[0])
        if sku.split("-")[0] not in allowed or not p or p.get("id") != sku or sku in found:
            continue
        found[sku] = {
            "id": sku,
            "name": p["name"][:120],
            "url": url,
            "size": (p.get("weights", {}).get("sizeDescription") or p.get("size") or "")[:30],
            "price": (p.get("pricing", {}).get("displayPrice") or p.get("displayPrice") or "")[:25],
        }
        if len(found) >= MAX_RESULTS:
            break
    if products and not found:
        raise ValueError("No linked results")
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
        "summary": (product.get("summary") or "")[:180],
        "storage": (product.get("storageInstruction") or "")[:90],
        "stock": offer["availability"].rsplit("/", 1)[-1][:32],
        "issues": issues,
        "digest": sha256(html.encode()).hexdigest(),
    }


def failure(exc):
    if isinstance(exc, HTTPError):
        return f"HTTP {exc.code}"
    if isinstance(exc, TimeoutError):
        return "Timeout"
    if isinstance(exc, (URLError, OSError)):
        return "Network unavailable"
    return "Unexpected page or inconsistent data"


def snapshot(saved):
    if saved["url"] != search_url(saved["query"]) or not re.fullmatch(
        "[a-f0-9]{64}", saved["digest"]
    ):
        raise ValueError("Invalid search metadata")
    hits = {}
    for row in saved["products"]:
        sku, url = row["id"], row["url"]
        if not (
            re.fullmatch(r"[0-9]+-[0-9]+-[0-9]+", sku)
            and sku not in hits
            and uk_scan.permitted(url)
            and url.startswith(SITE + "/ecom/products/")
            and url.endswith("/" + sku)
        ):
            raise ValueError("Invalid listing")
        hits[sku] = {k: row[k][:limit] for k, limit in (("name", 120), ("size", 30), ("price", 25))}
        hits[sku].update(id=sku, url=url)
    if not 0 < len(hits) <= MAX_RESULTS:
        raise ValueError("Invalid result count")
    return saved["query"], saved["digest"], hits


class Session:
    """Only search results confer permission to read a product. Charge attempts before I/O."""

    retailer = "Waitrose UK"
    url_for = staticmethod(search_url)
    extract = staticmethod(listings)
    verify = staticmethod(detail)

    def __init__(self, search_reader=uk_scan._read_html, page_reader=uk_scan.fetch, *, saved=None):
        self.archive = snapshot(saved) if saved is not None else None
        self.search_reader = search_reader
        self.page_reader = page_reader
        self.searches = []
        self.hits = {}
        self.pages = {}
        self.inspections = []

    def search_products(self, query: str) -> dict:
        """Search the brief’s retailer by simple unbranded product terms. Returns listing IDs, sizes and prices."""
        if len(self.searches) >= MAX_SEARCHES:
            return {"error": "Search limit reached"}
        event = {"query": query[:60], "ids": []}
        self.searches.append(event)
        try:
            url = self.url_for(query)
        except ValueError:
            event["error"] = "Invalid search terms"
            return event
        if self.archive is not None:
            term, digest, results = self.archive
            if term.casefold() != query.casefold():
                event["error"] = "Query unavailable in saved search"
                return event
        else:
            try:
                html = self.search_reader(url)
                results = self.extract(html, query)
                digest = sha256(html.encode()).hexdigest()
            except ERRORS as exc:
                event["error"] = failure(exc)
                return event
        event.update(ids=list(results), digest=digest)
        for sku, item in results.items():
            self.hits.setdefault(sku, item)
        return {
            "results": [{k: v for k, v in item.items() if k != "url"} for item in results.values()],
            "remaining_searches": MAX_SEARCHES - len(self.searches),
        }

    def _inspect(self, sku):
        hit = self.hits[sku]
        try:
            return self.verify(hit, self.page_reader(hit["url"]))
        except ERRORS as exc:
            return {
                "id": sku,
                "url": hit["url"],
                "issues": [failure(exc)],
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

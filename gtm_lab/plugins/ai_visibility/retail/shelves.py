"""Three fixed UK discovery routes. A result only grants access to its own listing."""

import json
import re
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urljoin, urlsplit

from .. import candidates, uk_scan
from ..discovery import canonical
from . import waitrose

DIRECT = "https://www.coffeesuppliesdirect.co.uk"
ROUTES = {
    "waitrose": ("Waitrose", waitrose.search_url("decaf pods")),
    "maxi": ("MaxiCoffee UK", candidates.INDEXES["MaxiCoffee category"]),
    "direct": ("Coffee Supplies Direct", DIRECT + "/search?q=nespresso+decaf"),
}


def listing_id(shop, url):
    pattern = {
        "waitrose": r"https://www\.waitrose\.com/ecom/products/[a-z0-9-]+/(\d+-\d+-\d+)",
        "maxi": r"https://www\.maxicoffee\.com/en-gb/[a-zA-Z0-9-]+-p-(\d+)\.html",
        "direct": re.escape(DIRECT) + r"/products/([a-z0-9-]{1,160})",
    }[shop]
    match = re.fullmatch(pattern, url)
    if not match:
        raise ValueError("Unexpected listing address")
    return shop + ":" + match[1]


class SearchLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag != "a" or not a.get("aria-label"):
            return
        href = a.get("href") or ""
        if re.fullmatch(r"/products/[a-z0-9-]+\?_pos=\d+&[^#]+", href):
            url = DIRECT + href.partition("?")[0]
            self.links.setdefault(url, a["aria-label"][:180])


def objects(doc):
    for raw in doc.schemas:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for node in data if isinstance(data, list) else [data]:
            if isinstance(node, dict):
                yield node
                if isinstance(node.get("@graph"), list):
                    yield from (n for n in node["@graph"] if isinstance(n, dict))


def reference_index(nodes, url):
    by_id = {}
    for node in nodes:
        identifier = node.get("@id")
        if isinstance(identifier, str) and identifier:
            try:
                key = urljoin(url, identifier)
            except ValueError:
                continue
            by_id.setdefault(key, []).append(node)
    return by_id


def resolve_terms(offer, by_id, url):
    """Join only purchase terms defined on this page. Never retrieve an @id."""
    if isinstance(offer, list) and len(offer) == 1:
        offer = offer[0]
    if not isinstance(offer, dict):
        return {}

    fields = {
        "priceSpecification",
        "shippingDetails",
        "eligibleTransactionVolume",
        "eligibleQuantity",
        "shippingDestination",
        "referenceQuantity",
        "eligibleRegion",
        "ineligibleRegion",
        "addressCountry",
    }

    remaining = 256

    def resolve(value, depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 4:
            raise ValueError("Offer reference limit")
        if isinstance(value, list):
            return [resolve(entry, depth) for entry in value]
        if not isinstance(value, dict):
            return value
        item = value.copy()
        identifier = item.get("@id")
        if isinstance(identifier, str):
            for definition in by_id.get(urljoin(url, identifier), []):
                for k, v in definition.items():
                    if k == "@id":
                        continue
                    if k in item and item[k] != v:
                        raise ValueError("Conflicting offer references")
                    item[k] = v
            if not item.keys() - {"@id", "@type", "@context"}:
                raise ValueError("Missing offer reference")
        for key in fields.intersection(item):
            item[key] = resolve(item[key], depth + 1)
        return item

    try:
        return resolve(offer, 0)
    except ValueError:
        return dict(offer, _conflict=True)


def graph(doc, kind):
    (node,) = [
        obj
        for raw in doc.schemas
        for obj in json.loads(raw).get("@graph", [])
        if obj.get("@type") == kind
    ]
    return node


def cards(shop, html):
    if shop == "waitrose":
        return [
            dict(hit, id=listing_id(shop, hit["url"]))
            for hit in waitrose.listings(html, "decaf pods").values()
        ]
    doc = uk_scan.Extract()
    doc.feed(html)
    if shop == "direct":
        if not any('results found for "nespresso decaf"' in h.lower() for h in doc.headings):
            raise ValueError("Wrong result page")
        parser = SearchLinks()
        parser.feed(html)
        return [
            {"id": listing_id(shop, url), "url": url, "name": name, "price": ""}
            for url, name in parser.links.items()
        ][:40]
    if shop != "maxi" or graph(doc, "CollectionPage")["url"] != ROUTES[shop][1]:
        raise ValueError("Unexpected collection")
    linked = set(candidates.extract(ROUTES[shop][1], html))
    results = []
    for entry in graph(doc, "ItemList")["itemListElement"][:40]:
        p = entry["item"]
        url = p["url"]
        offer = p["offers"]
        if url not in linked or offer["url"] != url or offer["priceCurrency"] != "GBP":
            raise ValueError("Unlinked offer")
        results.append(
            {
                "id": listing_id(shop, url),
                "url": url,
                "name": p["name"][:180],
                "price": f"£{waitrose.pence(offer['price']) / 100:.2f}",
            }
        )
    return results


def waitrose_page(hit, html):
    native = hit["id"].split(":")[1]
    row = waitrose.detail(dict(hit, id=native), html)
    p = waitrose.parse(html)[1]["product"]
    contents = p.get("contents") or {}
    evidence = " ".join(
        str(contents.get(k) or "")
        for k in ("bopStatutoryDescription", "marketingDescBop", "brandedUsageInstr")
    )
    return {
        "brand": p["brand"],
        "text": evidence,
        "codes": p.get("barCodes") or [],
        "pence": row["pence"],
        "stock": row["stock"],
        "issues": row["issues"],
    }


def listing_key(raw, url):
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        resolved = urljoin(url, raw)
        if any(
            not key.startswith("utm_")
            and key not in {"gclid", "fbclid", "variant", "sku", "id", "product_id"}
            for key, _ in parse_qsl(urlsplit(resolved).query, keep_blank_values=True)
        ):
            return None
        base, _, selectors = canonical(resolved).partition("?")
        return base.rstrip("/"), selectors
    except ValueError:
        return None


def product_key(node, url):
    raw = node.get("url")
    if not raw:
        raw = node.get("@id")
        # A recommendation fragment names a node, not a listing.
        if isinstance(raw, str) and "#" in raw and not raw.endswith("#product"):
            return None
    return listing_key(raw, url)


def competing_listing(products, product, offer, index, url):
    # Both product and purchase URLs identify a listing. Check them
    # independently, including when another product links the selected offer.
    target = {listing_key(url, url), listing_key(offer.get("url"), url)} - {None}
    for other in products:
        if other is product:
            continue
        if product_key(other, url) in target:
            return True
        offers = other.get("offers", [])
        for ref in offers if isinstance(offers, list) else [offers]:
            other_url = resolve_terms(ref, index, url).get("url")
            if listing_key(other_url, url) in target:
                return True
    return False


def bound_listing(nodes, url):
    # Bind the base listing before trusting a seller's selected variant.
    index = reference_index(nodes, url)
    products = [node for node in nodes if node.get("@type") == "Product"]
    base = listing_key(url, url)
    (product,) = [node for node in products if product_key(node, url) == base]
    offer = resolve_terms(product["offers"], index, url)
    if competing_listing(products, product, offer, index, url):
        raise ValueError("Conflicting product records")
    return product, offer


def schema_page(shop, hit, html):
    doc = uk_scan.Extract()
    doc.feed(html)
    url = hit["url"]
    issues = []
    stock_in = ("http://schema.org/InStock", "https://schema.org/InStock")
    p, offer = bound_listing(list(objects(doc)), url)
    if shop == "maxi":
        sku = hit["id"].split(":")[1]
        if p["sku"] != sku or offer["url"] != url:
            raise ValueError("Wrong SKU")
        buttons = re.findall(r"<button\b[^>]*\badd-to-cart\b[^>]*>", html)
        if not any(f'data-pid="{sku}"' in b and "disabled" not in b for b in buttons):
            issues.append("Check order control")
    elif (
        not re.fullmatch(re.escape(url) + r"\?variant=\d+", offer["url"])
        or not isinstance(p.get("@id"), str)
        or not p["@id"].endswith("#product")
        or listing_key(p["@id"], url) != listing_key(url, url)
    ):
        raise ValueError("Wrong variant")
    if p["name"] != hit["name"] or offer["@type"] != "Offer":
        raise ValueError("Product mismatch")
    if offer["priceCurrency"] != "GBP" or offer["availability"] not in stock_in:
        issues.append("Check GBP price or availability")
    price = waitrose.pence(offer["price"])
    if hit["price"] and hit["price"] != f"£{price / 100:.2f}":
        issues.append("Price conflict")
    body = p.get("description") or ""
    if shop == "maxi" and re.search(
        r">\s*Compostable Capsule\s*</dt>\s*<dd[^>]*>\s*Home compostable\s*</dd>",
        html,
        re.IGNORECASE,
    ):
        body += ". Home compostable"
    return {
        "brand": p["brand"]["name"],
        "text": body,
        "offer": offer,
        "codes": [p[k] for k in ("gtin", "gtin13", "gtin14", "gtin12", "gtin8") if p.get(k)],
        "pence": price,
        "stock": offer["availability"].split("/")[-1][:25],
        "issues": issues,
    }


def inspect(hit, html):
    shop = hit["id"].split(":")[0]
    if listing_id(shop, hit["url"]) != hit["id"]:
        raise ValueError("Listing mismatch")
    facts = waitrose_page(hit, html) if shop == "waitrose" else schema_page(shop, hit, html)
    return dict(
        id=hit["id"],
        name=hit["name"],
        url=hit["url"],
        digest=sha256(html.encode()).hexdigest(),
        **facts,
    )

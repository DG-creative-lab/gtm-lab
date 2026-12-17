"""Three fixed UK discovery routes. A result only grants access to its own listing."""

import json
import re
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import urlsplit

from .. import candidates, uk_scan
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


def schema_page(shop, hit, html):
    doc = uk_scan.Extract()
    doc.feed(html)
    url = hit["url"]
    issues = []
    stock_in = ("http://schema.org/InStock", "https://schema.org/InStock")
    if shop == "maxi":
        p = graph(doc, "Product")
        sku = hit["id"].split(":")[1]
        if p["sku"] != sku or p["offers"]["url"] != url:
            raise ValueError("Wrong SKU")
        buttons = re.findall(r"<button\b[^>]*\badd-to-cart\b[^>]*>", html)
        if not any(f'data-pid="{sku}"' in b and "disabled" not in b for b in buttons):
            issues.append("Check order control")
    else:
        (p,) = [
            obj
            for raw in doc.schemas
            if (obj := json.loads(raw)).get("@type") == "Product" and "offers" in obj
        ]
        if (
            not re.fullmatch(re.escape(url) + r"\?variant=\d+", p["offers"]["url"])
            or p["@id"] != urlsplit(url).path + "#product"
        ):
            raise ValueError("Wrong variant")
    offer = p["offers"]
    if p["url"] != url or p["name"] != hit["name"] or offer["@type"] != "Offer":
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

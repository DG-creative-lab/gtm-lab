"""Read Sous Chef UK search cards and verify the advertised variant on its own page."""

import json
import re
from decimal import Decimal
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit

from gtm_lab.plugins.ai_visibility import uk_scan

from . import waitrose

SITE = "https://www.souschef.co.uk"


def search_url(query):
    waitrose.validate_query(query)
    return SITE + "/search?" + urlencode({"q": query})


def pack(name):
    sizes = re.findall(r"(?<![\w.,])(\d+(?:\.\d+)?)\s*(kg|g)\b", name, re.IGNORECASE)
    if len(sizes) != 1 or re.search(
        r"\d+\s*[x×]|multipack|bundle|trio|pack of", name, re.IGNORECASE
    ):
        return ""
    value, unit = sizes[0]
    grams = Decimal(value) * (1000 if unit.lower() == "kg" else 1)
    if not 0 < grams <= 1000000 or grams != grams.to_integral_value():
        return ""
    return f"{int(grams)}g"


def product_url(url):
    if not re.fullmatch(re.escape(SITE) + r"/products/[a-z0-9-]+", url):
        raise ValueError("Invalid product URL")
    return url


def read_product(url):
    return uk_scan._read_html(product_url(url))


class Cards(HTMLParser):
    """Bind a search card to its own image link. Discard tracking parameters."""

    def __init__(self, *, collection=False):
        super().__init__()
        self.collection = collection
        self.card = None
        self.rows = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("data-module") == "product-card":
            self.card = a
        if tag != "a" or self.card is None:
            return
        card, self.card = self.card, None
        href = urlsplit(urljoin(SITE, a.get("href", "")))
        if not (
            href.scheme == "https"
            and href.netloc == "www.souschef.co.uk"
            and (self.collection or "_pos=" in href.query)
        ):
            return
        url = product_url(SITE + href.path)
        item = json.loads(card["data-product-data"])
        sku = card["data-sku"]
        if not re.fullmatch("[A-Za-z0-9_-]{1,40}", sku) or not str(item["variant"]).isdigit():
            raise ValueError("Invalid stock code or variant")
        name = unescape(item["title"]).strip()
        amount = waitrose.pence(item["price"])
        row = {
            "id": sku,
            "url": url,
            "variant": str(item["variant"]),
            "name": name[:130],
            "size": pack(name),
            "price": f"£{amount / 100:.2f}",
        }
        if self.rows.setdefault(sku, row) != row:
            raise ValueError("Conflicting search cards")


def listings(html, query, *, cards=None):
    title = re.search("<title[^>]*>(.*?)</title>", html, re.DOTALL | re.IGNORECASE)
    if not title or '"' + query.casefold() + '"' not in unescape(title[1]).casefold():
        raise ValueError("Wrong search page")
    cards = cards if cards is not None else Cards()
    cards.feed(html)
    if not cards.rows and not re.search(r"\b0 results\b", title[1]):
        raise ValueError("No readable search results")
    return dict(list(cards.rows.items())[: waitrose.MAX_RESULTS])


def detail(hit, html):
    doc = uk_scan.Extract()
    doc.feed(html)
    schemas = [json.loads(s) for s in doc.schemas]
    (product,) = [
        p
        for p in schemas
        if isinstance(p, dict) and p.get("@type") == "Product" and p.get("offers")
    ]
    url = product_url(hit["url"])
    name = unescape(product["name"]).strip()
    if product["url"] != url or name != hit["name"]:
        raise ValueError("Wrong product")
    offers = product["offers"]
    variant_url = url + "?variant=" + hit["variant"]
    (offer,) = [
        o
        for o in offers
        if o.get("sku", product.get("sku") if len(offers) == 1 else None) == hit["id"]
        and (o["url"] == variant_url or (len(offers) == 1 and o["url"] == url))
    ]
    variant = unescape(offer["name"]).strip()
    if offer["@type"] != "Offer" or not (variant == name or variant.startswith(name + " - ")):
        raise ValueError("Wrong variant")
    amount = waitrose.pence(offer["price"])
    issues = []
    if offer["priceCurrency"] != "GBP" or hit["price"] != f"£{amount / 100:.2f}":
        issues.append("Price conflict")
    if offer["availability"] not in ("https://schema.org/InStock", "http://schema.org/InStock"):
        issues.append("Stock unconfirmed")
    size = pack(variant)
    if not size or (hit["size"] and hit["size"] != size):
        issues.append("Size unconfirmed")
    ingredients = re.findall(r"\bIngredients:\s*([^\n]+)", unescape(product["description"]))
    return {
        "id": hit["id"],
        "url": url,
        "offer": offer["url"],
        "name": variant[:145],
        "size": size,
        "pence": amount,
        "ingredients": ingredients[-1][:130] if ingredients else "",
        "stock": offer["availability"].rsplit("/", 1)[-1][:32],
        "issues": issues,
        "digest": sha256(html.encode()).hexdigest(),
    }


class Session(waitrose.Session):
    retailer = "Sous Chef UK"
    url_for = staticmethod(search_url)
    extract = staticmethod(listings)
    verify = staticmethod(detail)

    def __init__(self, search_reader=uk_scan._read_html, page_reader=read_product):
        super().__init__(search_reader, page_reader)

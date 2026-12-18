"""Bounded, operator-initiated reads of a UK catalogue and product pages."""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .discovery import LIMIT, Board, Check, OfferSignal, Page, canonical
from .identity import validate_gtin

INDEXES = (
    "https://grind.co.uk/collections/decaf",
    "https://alldecaf.co.uk/supermarket-pods/grind/",
)
PATHS = {
    "grind.co.uk": r"/products/[a-z0-9-]+",
    "www.waitrose.com": r"/ecom/products/[a-z0-9-]+/[\d-]+",
    "www.ocado.com": r"/products/[a-z0-9-]+/\d+",
    "peeko.co.uk": r"/products/[a-z0-9-]+",
    "www.trolley.co.uk": r"/product/[a-z0-9-]+/[A-Z0-9]+",
    "www.balancejournal.co": r"/food-drink/best-decaf-coffee-pods",
}
SIZE = 2500000


def permitted(url):
    if url in INDEXES:
        return True
    u = urlsplit(url)
    return bool(
        u.scheme == "https"
        and u.netloc in PATHS
        and not u.query
        and not u.fragment
        and re.fullmatch(PATHS[u.netloc], u.path)
    )


def response_product(url):
    """Resolve a single numeric selector only on an allowlisted Grind product."""
    parts = urlsplit(url)
    selector = re.fullmatch(r"variant=([0-9]{1,24})", parts.query)
    base = parts._replace(query="").geturl()
    if selector and parts.netloc == "grind.co.uk" and permitted(base):
        return base, selector[1]
    return url, ""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url, *, merchant=False, category=False):
    if category:
        from .candidates import INDEXES as categories

        if url not in categories.values():
            raise ValueError("Outside candidate category scope")
    elif merchant:
        from .merchant_pages import PAGES

        if url not in PAGES.values():
            raise ValueError("Outside merchant scope")
    elif not permitted(url):
        raise ValueError("Outside connector scope")
    return _read_html(url)


def _read_html(url):
    start = time.monotonic()
    req = Request(
        url, headers={"User-Agent": "GTMLab/1.0 (product research)", "Accept": "text/html"}
    )
    with build_opener(NoRedirect).open(req, timeout=6) as response:
        if response.status != 200 or response.headers.get_content_type() != "text/html":
            raise ValueError("Expected an HTML page")
        body = bytearray()
        while chunk := response.read1(65536):
            body.extend(chunk)
            if len(body) > SIZE or time.monotonic() - start > 9:
                raise ValueError("Response exceeds page budget")
        return body.decode("utf8", errors="replace")


class Extract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.schemas = []
        self.in_schema = False
        self.product_data = []
        self.in_next = False
        self.headings = []
        self.links = []
        self.skip = 0
        self.heading = False

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not self.skip:
            self.in_next = dict(attrs).get("id") == "__NEXT_DATA__"
        if tag == "script" and not self.skip and dict(attrs).get("type") == "application/ld+json":
            self.in_schema = True
        if tag in {"style", "script", "template", "noscript", "svg"}:
            self.skip += 1
        if self.skip:
            return
        if tag == "a" and (href := dict(attrs).get("href")) and len(self.links) < 1000:
            self.links.append(href)
        if tag in {"h1", "title"}:
            self.heading = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_schema = False
            self.in_next = False
        if tag in {"style", "script", "template", "noscript", "svg"}:
            self.skip = max(0, self.skip - 1)
        if tag in {"h1", "title"}:
            self.heading = False

    def handle_data(self, data):
        if self.in_next or (self.skip and "Shopify.current_product = Object.assign" in data):
            self.product_data.append(data)
        if self.in_schema and len(data) < 500000:
            self.schemas.append(data)
        if not self.skip:
            self.text.append(data)
            if self.heading:
                self.headings.append(data)


def links(index, extracted):
    candidates = {}
    for href in extracted.links:
        try:
            url = canonical(urljoin(index, href))
        except ValueError:
            continue
        if not permitted(url) or url in INDEXES:
            continue
        u = urlsplit(url)
        if "pod" not in u.path or (
            "decaf" not in u.path and "refills-of-compostable-coffee-pods" not in u.path
        ):
            continue
        if u.netloc != "grind.co.uk" and "grind" not in u.path:
            continue
        candidates[url] = Page(url=url, label=u.netloc, origin="Index link", via=index)
        if len(candidates) >= 6:
            break
    return candidates


def valid_codes(values):
    codes = set()
    for value in values:
        if isinstance(value, str) and value:
            try:
                codes.add(validate_gtin(value))
            except ValueError:
                continue
    return sorted(codes)


def primary_barcodes(url, records):
    """Only the featured product may contribute page-level codes, never recommendations."""
    u = urlsplit(url)
    for raw in records:
        try:
            if u.netloc == "www.waitrose.com":
                product = json.loads(raw)["props"]["pageProps"]["product"]
                if product["id"] == u.path.split("/")[-1] and product["brand"] == "Grind":
                    values = product.get("barCodes")
                    if isinstance(values, list):
                        return valid_codes(values)
            if u.netloc == "peeko.co.uk":
                marker = "Shopify.current_product = Object.assign({},"
                _, _, data = raw.partition(marker)
                product = json.JSONDecoder().raw_decode(data.lstrip())[0]
                variants = product["variants"]
                if product["handle"] == u.path.split("/")[-1] and len(variants) == 1:
                    return valid_codes([variants[0]["barcode"]])
        except (ValueError, KeyError, IndexError, TypeError, RecursionError):
            continue
    return []


def variant_identity(url, group, item, offer):
    """Require the page's own Grind product group, pack and linked variant."""
    if (
        urlsplit(url).netloc != "grind.co.uk"
        or group.get("@type") != "ProductGroup"
        or group.get("url") != url
        or not isinstance(group.get("brand"), dict)
        or group["brand"].get("name") != "Grind"
    ):
        return {}
    link = item.get("url")
    if not isinstance(link, str) or link != offer.get("url"):
        return {}
    selector = re.fullmatch(re.escape(url) + r"\?variant=(\d{1,24})", link)
    count = re.match(r"([1-9]\d{0,2}) pods?\b", str(item.get("name", "")), re.IGNORECASE)
    if not selector or not count:
        return {}
    return {"selector": selector[1], "pack": int(count[1])}


def product_signals(url, schemas):
    """Keep only typed decaf offers from direct pages. Do not interpret aggregate prices."""
    host = urlsplit(url).hostname
    if host not in {"grind.co.uk", "www.waitrose.com", "www.ocado.com", "peeko.co.uk"}:
        return []
    offers = []
    for source in schemas[:20]:
        try:
            data = json.loads(source)
        except (ValueError, RecursionError):
            continue
        items = data.get("@graph", [data]) if isinstance(data, dict) else data
        if not isinstance(items, list):
            continue
        for group in items[:40]:
            if not isinstance(group, dict):
                continue
            variants = (
                group.get("hasVariant", []) if group.get("@type") == "ProductGroup" else [group]
            )
            if not isinstance(variants, list):
                continue
            for item in variants[:60]:
                if not isinstance(item, dict) or item.get("@type") != "Product":
                    continue
                name = str(item.get("name", "")).casefold()
                if not re.search(r"\bdecaf(?:feinated)?\b", name) or not re.search(
                    r"\b(?:pods?|capsules?)\b", name
                ):
                    continue
                if host != "grind.co.uk" and not re.search(r"\bgrind\b", name):
                    continue
                blend = (
                    "House decaf"
                    if "house" in name
                    else "Dark decaf"
                    if "dark" in name
                    else "Decaf"
                )
                sku = str(item.get("sku", ""))
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", sku):
                    sku = ""
                raw = item.get("offers")
                for offer in (raw if isinstance(raw, list) else [raw])[:8]:
                    if (
                        not isinstance(offer, dict)
                        or offer.get("@type") != "Offer"
                        or offer.get("priceCurrency") != "GBP"
                    ):
                        continue
                    value = str(offer.get("price", ""))
                    price = (
                        f"£{float(value):.2f}"
                        if re.fullmatch(r"\d{1,5}(?:\.\d{1,2})?", value)
                        else ""
                    )
                    state = str(offer.get("availability", "")).split("/")[-1]
                    status = {
                        "InStock": "In stock",
                        "OutOfStock": "Out of stock",
                        "SoldOut": "Out of stock",
                        "PreOrder": "Preorder",
                    }.get(state, "Unknown")
                    codes = valid_codes(
                        item.get(k) for k in ("gtin", "gtin8", "gtin12", "gtin13", "gtin14")
                    )
                    row = OfferSignal(
                        **variant_identity(url, group, item, offer),
                        blend=blend,
                        sku=sku,
                        price=price,
                        availability=status,
                        gtin=codes[0] if len(codes) == 1 else "",
                    )
                    if row not in offers:
                        offers.append(row)
                    if len(offers) == 6:
                        return offers
    return offers


def inspect(url):
    at = datetime.now(UTC).isoformat()
    try:
        html = fetch(url)
        doc = Extract()
        doc.feed(html)
        doc.close()
        text = " ".join(" ".join(doc.text).split()).casefold()
        title = " ".join(" ".join(doc.headings).split()).casefold()
        if not title or re.search(
            "access denied|are you human|just a moment|captcha|not found", title
        ):
            return Check(at=at, status="Page unavailable"), {}
        digest = sha256(text.encode()).hexdigest()
        if url in INDEXES:
            found = links(url, doc)
            return Check(at=at, status=f"{len(found)} candidate links", digest=digest), found
        signals = []
        if re.search(r"\bdecaf(?:feinated)?\b", title) and re.search(r"\bpods?\b", title):
            signals.append("Decaf pods in heading")
        for label, pattern in [
            ("Grind decaf mention", r"\bgrind(?:\W+\w+){0,4}\W+decaf\b"),
            ("House decaf", r"\bhouse (?:blend )?decaf\b|\bdecaf house\b"),
            ("Dark decaf", r"\bdark (?:blend )?decaf\b|\bdecaf dark\b"),
            ("Home composting", r"home[ -]compostable"),
            ("Sold-out wording", r"sold out|out of stock"),
            ("Order control wording", r"add to (?:basket|cart|bag|trolley)|one time purchase"),
        ]:
            if re.search(pattern, text):
                signals.append(label)
        if m := re.search(r"\b(\d{1,3}) (?:nespresso®? compatible )?(?:coffee )?pods\b", title):
            signals.append(m[1] + " pods in heading")
        offers = product_signals(url, doc.schemas)
        return Check(
            at=at,
            status="Signals found" if offers or signals else "No clear signals",
            signals=signals,
            offers=offers,
            barcodes=primary_barcodes(url, doc.product_data),
            digest=digest,
        ), {}
    except HTTPError as error:
        status = f"HTTP {error.code}"
        error.close()
    except (OSError, ValueError, AssertionError):
        status = "Could not read page"
    return Check(at=at, status=status), {}


def scan(board):
    pages = {p.url: p for p in board.pages}
    indexes = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for index, (check, found) in zip(INDEXES, pool.map(inspect, INDEXES), strict=True):
            indexes[index] = check
            for url, page in found.items():
                if url in pages:
                    pages[url] = pages[url].model_copy(update={"via": index})
                elif len(pages) < LIMIT:
                    pages[url] = page
        urls = [
            url
            for url, p in pages.items()
            if permitted(url) and (p.origin in {"UK research", "Index link"} or p.via or p.check)
        ][:12]
        for url, (check, _) in zip(urls, pool.map(inspect, urls), strict=True):
            pages[url] = pages[url].with_check(check)
    return Board(pages=list(pages.values()), indexes=indexes)


def search_uk(query, key):
    params = urlencode(
        {
            "engine": "google",
            "google_domain": "google.co.uk",
            "gl": "uk",
            "hl": "en",
            "q": query,
            "api_key": key,
        }
    )
    try:
        with build_opener(NoRedirect).open(
            "https://serpapi.com/search.json?" + params, timeout=10
        ) as response:
            payload = json.loads(response.read(2000000))
        if (
            not isinstance(payload, dict)
            or payload.get("error")
            or not isinstance(payload.get("organic_results"), list)
        ):
            raise ValueError
    except (OSError, ValueError):
        raise ValueError("Search unavailable. Check SerpApi access and quota.") from None
    found = []
    for result in payload["organic_results"][:10]:
        url = result.get("link") if isinstance(result, dict) else None
        if not isinstance(url, str) or len(url) > 1000 or key in url:
            continue
        try:
            found.append(canonical(url))
        except ValueError:
            continue
    return list(dict.fromkeys(found))

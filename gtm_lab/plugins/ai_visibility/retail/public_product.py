"""Read only public product pages returned by search. No cookies, redirects or scripts."""

import ipaddress
import json
import re
import socket
import time
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
from http.client import HTTPSConnection
from urllib.parse import parse_qsl, urljoin, urlsplit

from .. import uk_scan
from ..discovery import canonical
from ..identity import gtin_key, validate_gtin
from ..merchant_pages import pack_evidence
from . import cross_retail, waitrose
from .offer_terms import (
    CAFFEINE_EXCLUSION,
    DECAF_EXCLUSION,
    OTHER_EXCLUSION,
    PURCHASE_WAIVER,
    decaf_conflict,
    offer_copy,
    original_compatible,
    original_denied,
    pack_text,
    restrictions,
)

REGION_FIELDS = {"eligibleRegion", "ineligibleRegion"}
REGION_TYPES = {"Country", "DefinedRegion", "Place", "AdministrativeArea"}


def host(url):
    return urlsplit(url).hostname.removeprefix("www.")


def product_link(raw):
    if not isinstance(raw, str) or len(raw) > 600 or "\\" in raw or any(ord(c) < 32 for c in raw):
        raise ValueError("Invalid URL")
    if any(
        k not in {"variant", "sku", "id", "product_id", "gclid", "fbclid"}
        and not k.startswith("utm_")
        for k, _ in parse_qsl(urlsplit(raw).query, keep_blank_values=True)
    ):
        raise ValueError("Unknown product selector")
    url = canonical(raw)
    u = urlsplit(url)
    if (
        not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,24}", u.hostname)
        or u.hostname.endswith((".internal", ".arpa", ".test", ".onion", ".invalid"))
        or not re.fullmatch(r"/[a-zA-Z0-9_./~%-]{2,380}", u.path)
        or re.search(r"%(?:2f|5c|25|2e|00|0d|0a)", u.path, re.IGNORECASE)
        or re.search(
            r"(?:^|/)(?:account|login|checkout|cart|admin|api|logout|subscribe|order|basket)(?:/|$)",
            u.path,
            re.IGNORECASE,
        )
        or (
            u.query
            and not re.fullmatch(r"(?:variant|sku|id|product_id)=[A-Za-z0-9_-]{1,50}", u.query)
        )
        or not re.search(
            r"decaf|deca-|dek\b|coffee|capsul|nespresso|pods?|/product[s]?/|/p/",
            u.path,
            re.IGNORECASE,
        )
    ):
        raise ValueError("Not a public product route")
    return url


def public_address(name):
    answers = socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM)
    for _, _, _, _, addr in answers:
        ip = ipaddress.ip_address(addr[0])
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or getattr(ip, "ipv4_mapped", None)
        ):
            raise ValueError("Non-public address")
    if not answers:
        raise ValueError("Empty DNS answer")
    return next((a[4][0] for a in answers if a[0] == socket.AF_INET), answers[0][4][0])


class PublicHTTPS(HTTPSConnection):
    def connect(self):
        # Pin the vetted numeric destination while retaining the original TLS name.
        ip = public_address(self.host)
        raw = socket.create_connection((ip, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def fetch(url):
    u = urlsplit(product_link(url))
    conn = PublicHTTPS(u.hostname, timeout=7)
    start = time.monotonic()
    try:
        conn.request(
            "GET",
            u.path + ("?" + u.query if u.query else ""),
            headers={
                "User-Agent": "GTMLab/1.0 (product research)",
                "Accept": "text/html",
                "Accept-Encoding": "identity",
            },
        )
        with conn.getresponse() as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                raise ValueError("No direct product page")
            body = bytearray()
            while chunk := response.read1(65536):
                body.extend(chunk)
                if len(body) > uk_scan.SIZE or time.monotonic() - start > 12:
                    raise ValueError("Page limit")
            return body.decode("utf-8", errors="replace")
    finally:
        conn.close()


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


def same_url(raw, url):
    if not isinstance(raw, str) or not raw.strip():
        return False
    try:
        return product_link(urljoin(url, raw)).rstrip("/") == url.rstrip("/")
    except (ValueError, TypeError):
        return False


def code_for(p):
    codes = {
        gtin_key(validate_gtin(p[k]))
        for k in ("gtin", "gtin8", "gtin12", "gtin13", "gtin14")
        if p.get(k)
    }
    return next(iter(codes)) if len(codes) == 1 else ""


def match_terms(text):
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def uk_route(url):
    return host(url).endswith(".uk") or bool(re.search(r"/(?:uk|en-gb|gb)/", urlsplit(url).path))


def brand_hint(url, targets):
    """A routing hint only. A domain name cannot prove ownership."""
    site = host(url).split(".")
    label = site[-3] if len(site) > 2 and site[-2:] == ["co", "uk"] else site[-2]
    for item in targets.values():
        brand = match_terms(item["brand"])
        token = re.sub(r"^(?:cafes?|caffe)|(?:espresso|caffe|farmersorigins)$", "", brand)
        if match_terms(label) in {brand, token, token + "coffee", brand + "uk", token + "uk"}:
            return item["brand"]
    return ""


class ProductMarkup(HTMLParser):
    """Read scoped Schema.org properties from markup attributes and element text."""

    VOID = frozenset(
        [
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        ]
    )

    def __init__(self):
        super().__init__()
        self.stack = []
        self.products = []
        self.captures = []
        self.inert = []

    # Each sibling group ends at its enclosing container. Do not close an
    # outer list item or cell when a nested list or table starts.
    SIBLINGS = (
        ({"li"}, {"ul", "ol", "menu"}),
        ({"dt", "dd"}, {"dl"}),
        ({"td", "th"}, {"tr", "table"}),
        ({"tr"}, {"thead", "tbody", "tfoot", "table"}),
        ({"thead", "tbody", "tfoot"}, {"table"}),
        ({"option"}, {"optgroup", "select", "datalist"}),
        ({"optgroup"}, {"select"}),
        ({"rt", "rp"}, {"ruby"}),
    )
    BLOCK = re.compile(
        r"address|article|aside|blockquote|details|div|dl|fieldset|figcaption|figure|footer|"
        r"form|h[1-6]|header|hgroup|hr|main|menu|nav|ol|p|pre|section|table|ul"
    )

    def close_previous(self, siblings, containers):
        for open_tag, _ in reversed(self.stack):
            if open_tag in containers:
                break
            if open_tag in siblings:
                self.handle_endtag(open_tag)
                break

    def handle_starttag(self, tag, attrs):
        # Hidden markup cannot implicitly close any enclosing live element.
        if tag in {"template", "noscript", "svg", "script", "style"}:
            self.inert.append(tag)
            return
        if self.inert:
            return
        a = dict(attrs)
        if self.BLOCK.fullmatch(tag):
            self.close_previous({"p"}, {"button", "table", "td", "th", "template"})
        for siblings, containers in self.SIBLINGS:
            if tag in siblings:
                self.close_previous(siblings, containers)
                break
        parent = self.stack[-1][1] if self.stack else None
        scope = parent
        prop = a.get("itemprop")
        if "itemscope" in a:
            scope = None
            uri = (a.get("itemtype") or "").replace("http://", "https://")
            kind = (
                uri.removeprefix("https://schema.org/")
                if uri.startswith("https://schema.org/")
                else ""
            )
            if kind == "Product":
                scope = {"@type": kind}
                self.products.append(scope)
            elif parent and (
                parent["@type"] == "Product"
                and (prop, kind) in {("offers", "Offer"), ("brand", "Brand")}
                or parent["@type"] == "Offer"
                and (
                    (prop, kind) == ("shippingDetails", "OfferShippingDetails")
                    or (prop, kind) == ("eligibleQuantity", "QuantitativeValue")
                    or (
                        prop == "priceSpecification"
                        and kind in {"PriceSpecification", "UnitPriceSpecification"}
                    )
                    or (prop, kind) == ("eligibleTransactionVolume", "PriceSpecification")
                    or (prop in REGION_FIELDS and kind in REGION_TYPES)
                )
                or parent["@type"] in {"Offer", "PriceSpecification", "UnitPriceSpecification"}
                and prop == "validForMemberTier"
                or parent["@type"] == "OfferShippingDetails"
                and prop == "shippingDestination"
                and kind in REGION_TYPES
            ):
                scope = {"@type": kind}
                self.property(parent, prop, scope)
        elif scope and prop in {
            "url",
            "name",
            "description",
            "price",
            "priceCurrency",
            "priceType",
            "validForMemberTier",
            "availability",
            "gtin",
            "gtin8",
            "gtin12",
            "gtin13",
            "gtin14",
            "eligibleTransactionVolume",
            "minPrice",
            "maxPrice",
            "validFrom",
            "validThrough",
            "priceValidUntil",
            "availabilityStarts",
            "availabilityEnds",
            "eligibleQuantity",
            "minValue",
            "maxValue",
            "value",
            "doesNotShip",
            "shippingDestination",
            "addressCountry",
            "identifier",
            *REGION_FIELDS,
        }:
            attribute = {
                "meta": "content",
                "link": "href",
                "a": "href",
                "data": "value",
                "meter": "value",
                "time": "datetime" if "datetime" in a else None,
            }.get(tag)
            if attribute:
                self.property(scope, prop, a.get(attribute))
            elif tag not in self.VOID:
                self.captures.append((len(self.stack), scope, prop, []))
        if len(self.stack) > 256:
            raise ValueError("Nested markup limit")
        if tag not in self.VOID:
            self.stack.append((tag, scope))

    @staticmethod
    def property(scope, prop, value):
        if (
            prop in REGION_FIELDS | {"shippingDetails", "shippingDestination", "priceSpecification"}
            and prop in scope
        ):
            previous = scope[prop]
            scope[prop] = [*previous, value] if isinstance(previous, list) else [previous, value]
        elif prop in scope:
            if isinstance(value, dict):
                scope[prop] = None
            elif scope[prop] != value:
                scope["_conflict"] = True
        else:
            scope[prop] = value

    def handle_data(self, data):
        if not self.inert and self.captures and self.stack:
            _, scope, _, chunks = self.captures[-1]
            if self.stack[-1][1] is scope:
                chunks.append(data)

    def handle_endtag(self, tag):
        if self.inert:
            if self.inert[-1] == tag:
                self.inert.pop()
            return
        # Closing an ancestor also closes children with omitted end tags.
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                break
        else:
            return
        while len(self.stack) > index:
            self.stack.pop()
            if self.captures and self.captures[-1][0] == len(self.stack):
                _, scope, prop, chunks = self.captures.pop()
                self.property(scope, prop, "".join(chunks).strip())


def facts(url, html, targets):
    doc = uk_scan.Extract()
    doc.feed(html)
    row = {
        "digest": sha256(html.encode()).hexdigest(),
        "heading": " ".join(" ".join(doc.headings).split())[:140],
        "gtin": "",
        "name": "",
        "brand": "",
        "packs": [],
        "original": False,
        "pence": None,
        "issues": [],
    }
    # Keep unbound text indications separate from product-level facts.
    visible = " ".join(" ".join(doc.text).lower().split())
    row["mentions"] = [
        label
        for label, pattern in (
            ("Decaf", cross_retail.DECAF),
            ("Original", r"nespresso[®*™\s-]+original"),
            ("Home composting", r"home[- ]compost"),
            ("GBP", r"£\s?\d"),
        )
        if re.search(pattern, visible)
    ]
    issues = row["issues"]
    products = [o for o in objects(doc) if o.get("@type") == "Product"]
    bound = [o for o in products if same_url(o.get("url") or o.get("@id"), url)]
    markup = ProductMarkup()
    markup.feed(html)
    if markup.products and products:
        issues.append("Multiple product formats need review")
    if not products and len(markup.products) == 1:
        bound = [o for o in markup.products if same_url(o.get("url"), url)]
        row["format"] = "microdata"
    if len(bound) != 1:
        issues.append("No unique product bound to this URL")
        return row
    p = bound[0]
    if any(
        isinstance(o, dict) and o.get("_conflict") for o in (p, p.get("brand"), p.get("offers"))
    ):
        issues.append("Conflicting fields in product markup")
        return row
    name = unescape(p.get("name") or "")[:180]
    brand = p.get("brand") or ""
    if isinstance(brand, dict):
        brand = brand.get("name") or ""
    brand = unescape(brand)[:64]
    description = " ".join(
        unescape(re.sub("<[^>]*>", " ", p.get("description") or "")).lower().split()
    )
    text = " ".join((name.lower() + " " + description).split())
    try:
        gtin = code_for(p)
    except (ValueError, TypeError):
        gtin = ""
    # Count pieces, never infer a pack size from a mass such as 10 x 53 g.
    count_text = re.sub(r"\b\d+\s*[x×]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|ml)\b", " ", text)
    count_text_for_pack = pack_text(count_text)
    packs = cross_retail.counts(count_text_for_pack)
    _, product_bundle = pack_evidence(count_text_for_pack)
    if count_text != text:
        issues.append("Check weight and quantity")
    machine_text = OTHER_EXCLUSION.sub(
        " ", DECAF_EXCLUSION.sub(" ", CAFFEINE_EXCLUSION.sub(" ", text))
    )
    machine_text = PURCHASE_WAIVER.sub(" ", machine_text)
    original = original_compatible(machine_text) and not re.search(
        r"\b(?:not|incompatible|excluding|except\w*|vertuo|maestria|restrictions?)\b", machine_text
    )
    row.update(name=name, brand=brand, gtin=gtin, packs=packs, original=original)
    target = targets.get(gtin)
    if not target:
        issues.append("No matching catalogue barcode")
    else:
        token = match_terms(brand)
        known = match_terms(target["brand"])
        short = re.sub(r"^(?:cafes?|caffe)|(?:espresso|caffe|farmersorigins)$", "", known)
        if len(token) < 3 or token not in {known, short}:
            issues.append("Brand needs review")
    if (
        not re.search(cross_retail.DECAF, name, re.IGNORECASE)
        or not re.search(r"\b(?:capsules?|pods?)\b", text)
        or decaf_conflict(name.lower(), description)
    ):
        issues.append("Check decaf pod identity")
    if (
        packs != [10]
        or product_bundle
        or re.search(
            r"\b(?:case|bundle|multipack|subscription|variety|refillable|assortment|tassimo|a modo mio|dolce gusto|vertuo)\b",
            machine_text,
        )
    ):
        issues.append("Check single ten-pack")
    if not original:
        issues.append("Check Original compatibility")
    offer = p.get("offers")
    if isinstance(offer, list) and len(offer) == 1:
        offer = offer[0]
    if (
        not isinstance(offer, dict)
        or offer.get("@type") != "Offer"
        or not same_url(offer.get("url"), url)
    ):
        issues.append("No single offer bound to this page")
        return row
    if offer.get("priceCurrency") == "GBP":
        try:
            row["pence"] = waitrose.pence(offer.get("price"))
        except (ValueError, ArithmeticError):
            pass
    if not row["pence"] or row["pence"] >= 600:
        issues.append("No GBP price under £6")
    if offer.get("availability") in (
        "http://schema.org/OutOfStock",
        "https://schema.org/OutOfStock",
    ):
        issues.append("Offer marked out of stock")
    elif offer.get("availability") not in (
        "http://schema.org/InStock",
        "https://schema.org/InStock",
    ):
        issues.append("Stock unconfirmed")
    terms = offer_copy(offer)
    if row["original"] and original_denied(terms):
        row["original"] = False
        issues.append("Check Original compatibility")
    for issue in restrictions(offer, text, terms, 10, row["pence"], uk=uk_route(url)):
        if issue not in issues:
            issues.append(issue)
    return row

"""Read only public product pages returned by search. No cookies, redirects or scripts."""

import ipaddress
import json
import re
import socket
import time
from hashlib import sha256
from html import unescape
from http.client import HTTPSConnection
from urllib.parse import urljoin, urlsplit

from .. import uk_scan
from ..discovery import canonical
from ..identity import gtin_key, validate_gtin
from . import cross_retail, waitrose


def host(url):
    return urlsplit(url).hostname.removeprefix("www.")


def product_link(raw):
    if not isinstance(raw, str) or len(raw) > 600 or "\\" in raw or any(ord(c) < 32 for c in raw):
        raise ValueError("Invalid URL")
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
        return canonical(urljoin(url, raw)).rstrip("/") == url.rstrip("/")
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
    if len(bound) != 1:
        issues.append("No unique product bound to this URL")
        return row
    p = bound[0]
    name = unescape(p.get("name") or "")[:180]
    brand = p.get("brand") or ""
    if isinstance(brand, dict):
        brand = brand.get("name") or ""
    brand = unescape(brand)[:64]
    text = " ".join(
        (name + " " + unescape(re.sub("<[^>]*>", " ", p.get("description") or ""))).lower().split()
    )
    try:
        gtin = code_for(p)
    except (ValueError, TypeError):
        gtin = ""
    packs = cross_retail.counts(text)
    original = bool(
        re.search(r"\bnespresso[®*™\s-]+original(?:line)?\b(?! blend)", text)
    ) and not re.search(
        r"\b(?:not|incompatible|excluding|except\w*|vertuo|maestria|restrictions?)\b", text
    )
    row.update(name=name, brand=brand, gtin=gtin, packs=packs, original=original)
    target = targets.get(gtin)
    if not target:
        issues.append("No matching catalogue barcode")
    else:
        token = match_terms(brand)
        known = match_terms(target["brand"])
        if len(token) < 3 or not (known in token or token in known):
            issues.append("Brand needs review")
    if not re.search(cross_retail.DECAF, name, re.IGNORECASE) or not re.search(
        r"\b(?:capsules?|pods?)\b", text
    ):
        issues.append("Check decaf pod identity")
    if packs != [10] or re.search(
        r"\b(?:case|bundle|multipack|subscription|variety|refillable|assortment|tassimo|a modo mio|dolce gusto|vertuo)\b",
        text,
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
    if offer.get("availability") not in ("http://schema.org/InStock", "https://schema.org/InStock"):
        issues.append("Stock unconfirmed")
    if not uk_route(url):
        issues.append("Check UK market")
    return row

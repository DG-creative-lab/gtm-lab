"""Read only public product pages returned by search. No cookies, redirects or scripts."""

import re
from functools import partial
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from gtm_lab.adapters.public_pages import PublicHTTPS, public_address
from gtm_lab.adapters.public_pages import fetch as read_page
from gtm_lab.plugins.ai_visibility import uk_scan
from gtm_lab.plugins.ai_visibility.commerce.links import product_link as validate_product
from gtm_lab.plugins.ai_visibility.commerce.offer_terms import offer_copy
from gtm_lab.plugins.ai_visibility.identity import gtin_key, validate_gtin
from gtm_lab.plugins.ai_visibility.merchant_pages import pack_evidence
from gtm_lab.plugins.ai_visibility.pilots.coffee import (
    CAFFEINE_EXCLUSION,
    DECAF_EXCLUSION,
    decaf_conflict,
    pack_text,
)

from . import cross_retail, shelves, waitrose
from .offer_terms import (
    OTHER_EXCLUSION,
    PURCHASE_WAIVER,
    original_compatible,
    original_denied,
    restrictions,
)

__all__ = ["PublicHTTPS", "fetch", "product_link", "public_address"]

product_link = partial(
    validate_product, route=r"decaf|deca-|dek\b|coffee|capsul|nespresso|pods?|/product[s]?/|/p/"
)
fetch = partial(read_page, validate=product_link)

REGION_FIELDS = {"eligibleRegion", "ineligibleRegion"}
REGION_TYPES = {"Country", "DefinedRegion", "Place", "AdministrativeArea"}


def host(url):
    return urlsplit(url).hostname.removeprefix("www.")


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
                and prop == "priceSpecification"
                and kind in {"PriceSpecification", "UnitPriceSpecification"}
                or parent["@type"] in {"Offer", "PriceSpecification", "UnitPriceSpecification"}
                and (
                    prop == "validForMemberTier"
                    or (prop, kind)
                    in {
                        ("eligibleQuantity", "QuantitativeValue"),
                        ("referenceQuantity", "QuantitativeValue"),
                        ("eligibleTransactionVolume", "PriceSpecification"),
                        ("shippingDetails", "OfferShippingDetails"),
                    }
                    or (prop in REGION_FIELDS and kind in REGION_TYPES)
                )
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
            "referenceQuantity",
            "billingDuration",
            "billingIncrement",
            "unitCode",
            "unitText",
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
    nodes = list(shelves.objects(doc))
    products = [o for o in nodes if o.get("@type") == "Product"]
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
    index = shelves.reference_index(nodes, url)
    offer = shelves.resolve_terms(p.get("offers"), index, url)
    if (
        not isinstance(offer, dict)
        or offer.get("@type") != "Offer"
        or not same_url(offer.get("url"), url)
    ):
        issues.append("No single offer bound to this page")
        return row
    if shelves.competing_listing(products, p, offer, index, url):
        issues.append("Conflicting product records")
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

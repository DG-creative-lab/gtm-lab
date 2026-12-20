"""Check researched compatibility routes without importing another shop's commercial terms."""

import json
import re
from dataclasses import dataclass
from hashlib import sha256
from html import unescape

from gtm_lab.plugins.ai_visibility.identity import gtin_key, validate_gtin
from gtm_lab.plugins.ai_visibility.uk_scan import Extract

from . import shelves


@dataclass(frozen=True)
class Route:
    publisher: str
    url: str
    kind: str
    brand: str
    term: str
    unconditional_claim: str = ""


ROUTES = {
    "05060399772518": Route(
        "CRU Kafe",
        "https://www.crukafe.com/collections/all/products/decaf",
        "brand",
        "Cru Kafe",
        "organic",
        "Our aluminium pods fit all Nespresso® Original machines.",
    ),
    "05060313403009": Route(
        "CafePod",
        "https://www.cafepod.com/products/decaf-brunch-blend-nespresso-compatible-coffee-pods",
        "brand",
        "CafePod",
        "brunch blend",
    ),
    "05060225470434": Route(
        "Caffè Nero",
        "https://www.caffenero.com/uk/shop/decaffeinated-coffee-capsules",
        "brand",
        "Caffè Nero",
        "original blend",
    ),
    "08003753168128": Route(
        "La Bottega del Caffè · Switzerland",
        "https://labottega-delcaffe.ch/en/products/illy-decaffeinato-nespresso-kompatible-kapseln-10-stk",
        "retailer",
        "illy",
        "espresso",
    ),
    "08711000397466": Route(
        "Viking · Ireland",
        "https://www.vikingdirect.ie/en/l-or-espresso-decaffeinato-ristretto-coffee-nespresso-capsules-pack-of-10-p-3697480",
        "retailer",
        "L'OR",
        "ristretto",
    ),
}


def product(doc):
    (item,) = [p for raw in doc.schemas if (p := json.loads(raw)).get("@type") == "Product"]
    return item


def extract(route, html):
    """Identify a specific variant before consulting its machine guidance."""
    doc = Extract()
    doc.feed(html)
    text = " ".join(" ".join(doc.text).split())
    if route.brand == "Cru Kafe":
        (start,) = re.finditer(r"\bvar productInfo\s*=\s*(?=\{)", html)
        info = json.JSONDecoder().raw_decode(html[start.end() :])[0]
        if (
            info["handle"] != "decaf"
            or info["title"] != "Organic Decaf"
            or product(doc)["@id"] != "/products/decaf#product"
        ):
            raise ValueError("Unexpected variant")
        (code,) = [v["barcode"] for v in info["variants"] if v["name"] == "Organic Decaf - 10 Pods"]
        return code, text, route.unconditional_claim
    if route.brand == "CafePod":
        p = shelves.graph(doc, "Product")
        if (
            p["url"] != route.url
            or p["name"] != "Decaf Brunch Blend"
            or "10 Nespresso® Original compatible coffee pods" not in text
        ):
            raise ValueError("Unexpected ten-pack")
        return p["gtin13"], text, "Our pods are compatible with Nespresso® Original machines"
    p = product(doc)
    name = unescape(p["name"]).casefold()
    if route.brand == "L'OR":
        if (
            p["sku"] != "3697480"
            or p["url"] != route.url.replace(".ie/en/", ".ie/")
            or not all(t in name for t in ("l'or", "ristretto", "decaffeinato", "pack of 10"))
        ):
            raise ValueError("Unexpected listing")
        (code,) = re.findall(r'<td itemprop="gtin13">\s*(\d+)\s*</td>', html)
        return code, unescape(p["description"]), "compatible with your Nespresso* Original machine"
    if p["url"] != route.url:
        raise ValueError("Unexpected product address")
    if route.brand == "illy":
        if (
            p["brand"]["name"].casefold() != "illy"
            or "decaffeinato" not in name
            or "(10 ct.)" not in name
        ):
            raise ValueError("Wrong product")
        return (
            p["gtin"],
            name + " " + p.get("description", ""),
            "Nespresso® Original compatible capsules",
        )
    # The brand currently presents a subscription SKU. Do not infer a retail code.
    return p.get("gtin13", ""), p["description"], ""


def check(page, html):
    key = page["gtin"]
    route = ROUTES[key]
    result = {
        "digest": sha256(html.encode()).hexdigest(),
        "source": route.url,
        "publisher": route.publisher,
        "support": "held",
        "reason": "Cannot bind the ten-pack to this source",
    }
    if (
        page["brand"].casefold() != route.brand.casefold()
        or route.term not in page["name"].casefold()
        or page["packs"] != [10]
        or not page["digest"]
    ):
        return result
    code, text, claim = extract(route, html)
    if not code or gtin_key(validate_gtin(code)) != key:
        return result
    result["gtin"] = key
    if (
        route.brand == "illy"
        and claim.casefold() in text.casefold()
        and "Model exceptions" in text
        and "25 July 2016" in text
    ):
        return {
            **result,
            "support": "conditional",
            "claim": claim,
            "reason": "Check machine model and purchase date. Some Original models bought after 25 July 2016 are excluded.",
        }
    if (
        not claim
        or claim.casefold() not in text.casefold()
        or re.search(
            r"(?:not|never|incompatible|except|excluding)\b[^.]{0,40}nespresso[®*\s]+original"
            r"|nespresso[®*\s]+original[^.]{0,30}(?:not supported|not compatible|incompatible|excluded)",
            text.replace("(not compatible with Nespresso* Vertuo machine)", ""),
            re.IGNORECASE,
        )
    ):
        return {**result, "reason": "Missing or conflicting Original evidence"}
    if route.unconditional_claim:
        _, _, following = text.casefold().partition(claim.casefold())
        if re.search(
            r"\b(?:except\w*|exclud\w*|maestria|restrictions?|limited to|does not fit)\b",
            following[:180],
        ):
            return {**result, "reason": "Check possible machine restrictions"}
    result["claim"] = claim
    if route.brand == "illy":
        return {**result, "reason": "Confirm machine exceptions for this barcode"}
    if route.brand == "CafePod":
        return {
            **result,
            "support": "conditional",
            "reason": "Confirm the shopper’s machine. Maestria is excluded."
            if "Maestria" in text
            else "Recheck the Maestria exception",
        }
    if route.brand == "L'OR":
        return {
            **result,
            "support": "range",
            "reason": "Range claim only. Confirm this variant with the brand.",
        }
    return {**result, "support": "confirmed", "reason": "Matching barcode and Original claim"}

"""Grind UK public catalogue probe. A fixed set of reads, never a general MCP client."""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPException
from urllib.request import Request, build_opener

from .identity import validate_gtin
from .merchant_pages import HOUSE, TASTER
from .query_plans import QUERIES, SEARCHES
from .uk_scan import NoRedirect

PROFILE = "https://grind.co.uk/.well-known/ucp"
ENDPOINT = "https://the-grind-website.myshopify.com/api/ucp/mcp"
VERSION = "2026-08-25"
AGENT = f"https://shopify.dev/ucp/agent-profiles/examples/{VERSION}/valid-with-capabilities.json"
GROUP = "6925611401273"
PRODUCT = "gid://shopify/Product/" + GROUP
DECAF = "gid://shopify/ProductVariant/40922412449849"
REGULAR = "gid://shopify/ProductVariant/40922412351545"
QUERY = "decaf coffee pods"
READS = {
    "search": ("search_catalog", {"query": QUERY}),
    "default": ("get_product", {"id": PRODUCT}),
    "selected": (
        "get_product",
        {"id": PRODUCT, "selected": [{"name": "Blend", "label": "House Decaf"}]},
    ),
    "lookup": ("lookup_catalog", {"ids": [DECAF]}),
}
FAILURES = (OSError, HTTPException, ValueError, TypeError, RecursionError)
ORIGINAL_FORMAT = r"(?:original[- ]style nespresso|nespresso original)"
HOME_COMPOSTABLE = r"home[- ]compostable"
AFFIRMATIVE_CLAIMS = {
    "original_affirmed": rf"compatible with {ORIGINAL_FORMAT}(?: machines?)?",
    "compost_affirmed": HOME_COMPOSTABLE,
}


def request_for(step):
    headers = {"User-Agent": "GTMLab/1.0 (product research)", "Accept": "application/json"}
    if step == "profile":
        return Request(PROFILE, headers=headers)
    args = {"meta": {"ucp-agent": {"profile": AGENT}}}
    params = {"arguments": args}
    if step != "list":
        if step in SEARCHES or step in QUERIES:
            name, catalog = "search_catalog", {"query": SEARCHES.get(step) or QUERIES[step]}
        elif step in READS:
            name, catalog = READS[step]
        else:
            raise ValueError("Unsupported catalogue operation")
        params["name"] = name
        args["catalog"] = {**catalog, "context": {"address_country": "GB"}}
    headers.update(
        {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    )
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list" if step == "list" else "tools/call",
        "params": params,
    }
    return Request(ENDPOINT, data=json.dumps(body).encode(), headers=headers)


def fetch(step):
    start = time.monotonic()
    with build_opener(NoRedirect).open(request_for(step), timeout=7) as response:
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError("Unexpected response")
        body = bytearray()
        while chunk := response.read1(65536):
            body.extend(chunk)
            if len(body) > 1_500_000 or time.monotonic() - start > 10:
                raise ValueError("Response exceeded budget")
    return json.loads(body)


def record(value):
    if not isinstance(value, dict):
        raise TypeError("Expected object")
    return value


def rows(value):
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("Unexpected list")
    return [record(x) for x in value]


def result(payload):
    reply = record(payload)
    if (
        reply.get("jsonrpc") != "2.0"
        or type(reply.get("id")) is not int
        or reply["id"] != 1
        or "error" in reply
    ):
        raise ValueError("Invalid RPC response")
    data = record(reply.get("result"))
    if data.get("isError", False) is not False:
        raise ValueError("Catalogue tool unavailable")
    return data


def capabilities(profile):
    ucp = record(record(profile).get("ucp"))
    services = rows(record(ucp.get("services")).get("dev.ucp.shopping"))
    mcp = [s for s in services if s.get("transport") == "mcp" and s.get("version") == VERSION]
    if ucp.get("version") != VERSION or len(mcp) != 1 or mcp[0].get("endpoint") != ENDPOINT:
        raise ValueError("Recheck the advertised endpoint and version")
    caps = record(ucp.get("capabilities"))
    return [
        key
        for key in (
            "dev.ucp.shopping.catalog.search",
            "dev.ucp.shopping.catalog.lookup",
            "dev.shopify.catalog",
        )
        if any(c.get("version") == VERSION for c in rows(caps.get(key, [])))
    ]


def tools(payload):
    available = rows(result(payload).get("tools"))
    return sorted(
        {name for name, _ in READS.values() if sum(t.get("name") == name for t in available) == 1}
    )


def barcode(v):
    codes = set()
    for field in ("gtin", "barcode", "gtin8", "gtin12", "gtin13", "gtin14"):
        value = v.get(field)
        if value is None or value == "":
            continue
        if not isinstance(value, str) or (field[4:].isdigit() and len(value) != int(field[4:])):
            return "Check format"
        try:
            codes.add(validate_gtin(value))
        except ValueError:
            return "Check format"
    if not codes:
        return "Not returned"
    return next(iter(codes)) if len(codes) == 1 else "Conflicting"


def content(payload):
    data = record(result(payload).get("structuredContent"))
    meta = record(data.get("ucp"))
    if meta.get("status", "success") != "success" or meta.get("version") != VERSION:
        raise ValueError("Unexpected negotiation")
    return data


def affirmative_description_claims(text):
    """Recognise stand-alone merchant claims in simple descriptions."""
    paragraphs = (
        re.findall(r"<p>([^<>]*)</p>", text)
        if re.fullmatch(r"(?:\s*<p>[^<>]*</p>)+\s*", text)
        else [text]
    )
    claims = {}
    for paragraph in paragraphs:
        for sentence in re.split(r"\.\s+", " ".join(paragraph.split()).removesuffix(".")):
            statement = re.sub(
                r"^(?:(?:our|these|the) )?(?:coffee )?(?:pods|capsules) are ", "", sentence
            )
            matched = next(
                (
                    key
                    for key, pattern in AFFIRMATIVE_CLAIMS.items()
                    if re.fullmatch(pattern, statement)
                ),
                None,
            )
            # Other prose can qualify or contradict the claim.
            if matched is None:
                return {}
            claims[matched] = True
    return claims


def extract(step, payload):
    """Require identifiers, option and SKU to agree. Keep only bounded fields."""
    data = content(payload)
    products = (
        rows(data.get("products"))
        if step in ("search", "lookup")
        else [record(data.get("product"))]
    )
    info = {}
    if step == "search":
        info = {
            "count": len(products),
            "more": record(data.get("pagination", {})).get("has_next_page") is True,
        }
    matches = [(i, p) for i, p in enumerate(products, 1) if p.get("id") == PRODUCT]
    if not matches and step == "search":
        return {**info, "status": "Group outside this page"}
    if len(matches) != 1:
        return {**info, "status": "Check group identity"}
    position, p = matches[0]
    if p.get("title") != "10 Pod Box" or p.get("handle") != "taster-pack-pods":
        return {**info, "status": "Check pack identity"}
    variants = rows(p.get("variants"))
    if step == "search":
        info.update(position=position, variants=len(variants))
    if step in ("default", "selected"):
        if len(variants) != 1:
            return {"status": "Ambiguous selection"}
        variant = variants[0]
    else:
        found = [v for v in variants if v.get("id") == DECAF]
        if not found and step == "search":
            return {**info, "status": "Decaf outside returned variants"}
        if len(found) != 1:
            return {**info, "status": "Check variant identity"}
        variant = found[0]
    decaf = variant.get("id") == DECAF
    label, sku = ("House Decaf", "PODTRIAL-D") if decaf else ("House", "PODTRIAL-H")
    selection = [{"name": "Blend", "label": label}]
    if (
        not decaf
        and variant.get("id") != REGULAR
        or variant.get("title") != label
        or variant.get("sku") != sku
        or variant.get("options") != selection
        or (step in ("selected", "default") and p.get("selected") != selection)
        or sum(v.get("sku") == sku for v in variants) != 1
    ):
        return {**info, "status": "Conflicting variant fields"}
    if step == "lookup":
        inputs = rows(variant.get("inputs", []))
        if len(inputs) != 1 or inputs[0].get("id") != DECAF or inputs[0].get("match") != "exact":
            return {"status": "Exact lookup unconfirmed"}
    price = record(variant.get("price", {}))
    amount = price.get("amount")
    stock = record(variant.get("availability", {})).get("available")
    text = record(variant.get("description", {})).get("html", "")
    text = text.casefold() if isinstance(text, str) else ""
    plans = record(variant.get("requires", {})).get("selling_plan")
    return {
        **info,
        "status": "Selection differs" if step == "selected" and not decaf else "Returned",
        "blend": label,
        "sku": sku,
        "id": variant["id"].split("/")[-1],
        "price": f"{amount // 100}.{amount % 100:02}"
        if price.get("currency") == "GBP" and type(amount) is int and 0 <= amount <= 9999999
        else "",
        "stock": "in_stock" if stock is True else "out_of_stock" if stock is False else "unknown",
        "gtin": barcode(variant),
        "url": p.get("url") if p.get("url") in (TASTER, HOUSE) else "",
        "variant_url": variant.get("url") if variant.get("url") in (TASTER, HOUSE) else "",
        "has_variant_url": bool(variant.get("url")),
        "checkout_link": bool(variant.get("checkout_url")),
        "plan": "Required" if plans is True else "Not required" if plans is False else "Unknown",
        "home_compostable": bool(re.search(rf"\b{HOME_COMPOSTABLE}\b", text)),
        "original": bool(re.search(rf"\b{ORIGINAL_FORMAT}\b", text)),
        **affirmative_description_claims(text),
        "names_decaf": "decaf" in text,
        "options": sum(
            len(rows(o.get("values", [])))
            for o in rows(p.get("options", []))
            if o.get("name") == "Blend"
        ),
    }


def digest(payload):
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def scan():
    try:
        profile = fetch("profile")
        caps = capabilities(profile)
        listing = fetch("list")
        available = tools(listing)
    except FAILURES as exc:
        raise ValueError(
            "Could not verify Grind’s profile and tool list. Previous evidence retained."
        ) from exc

    def check(step):
        name = READS[step][0]
        capability = {
            "search_catalog": "dev.ucp.shopping.catalog.search",
            "lookup_catalog": "dev.ucp.shopping.catalog.lookup",
            "get_product": "dev.shopify.catalog",
        }[name]
        if name not in available or capability not in caps:
            return {"status": "Not advertised"}
        try:
            raw = fetch(step)
            return {**extract(step, raw), "digest": digest(raw)}
        except FAILURES:
            return {"status": "Unavailable or unrecognised"}

    with ThreadPoolExecutor(max_workers=2) as pool:
        checks = dict(zip(READS, pool.map(check, READS), strict=True))
    if not any("digest" in check for check in checks.values()):
        raise ValueError("No catalogue calls succeeded. Previous evidence retained.")
    return {
        "checked": datetime.now(UTC).isoformat(),
        "origin": "Project check",
        "profile": PROFILE,
        "endpoint": ENDPOINT,
        "version": VERSION,
        "agent": AGENT,
        "query": QUERY,
        "capabilities": caps,
        "tools": available,
        "profile_digest": digest(profile),
        "tools_digest": digest(listing),
        "checks": checks,
    }

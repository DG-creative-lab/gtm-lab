"""Validate and normalise product references without fetching them."""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from pydantic import AnyHttpUrl, TypeAdapter

URL = TypeAdapter(AnyHttpUrl)


def canonical(url: str):
    link = URL.validate_python(url)
    if link.scheme != "https" or link.username or link.password or link.port != 443:
        raise ValueError("Use a public HTTPS page without sign-in details.")
    host = link.host or ""
    if "." not in host or host.endswith((".local", ".localhost")) or re.fullmatch(r"[\d.]+", host):
        raise ValueError("Use a public website.")
    # Keep product selectors. Skip tracking parameters and never store search credentials.
    params = [(k, v) for k, v in link.query_params() if k in {"variant", "sku", "product_id", "id"}]
    return str(
        link.build(
            scheme="https",
            host=host,
            path=(link.path or "/")[1:],
            query=None if not params else urlencode(sorted(params)),
        )
    )


def product_link(raw, *, route=r"/(?:products?|p)/[^/]+"):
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
            route,
            u.path,
            re.IGNORECASE,
        )
    ):
        raise ValueError("Not a public product route")
    return url


def links(text):
    return [m.rstrip(".,;:!?") for m in re.findall(r'https://[^\s<>"\])]+', text)][:40]


def offer_destinations(offer):
    return {url.rstrip("/") for k in ("url", "variant_url", "base_url") if (url := offer.get(k))}

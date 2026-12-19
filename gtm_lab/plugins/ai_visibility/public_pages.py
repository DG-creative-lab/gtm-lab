"""Read-only product page transport. No ambient credentials, scripts or redirects."""

import ipaddress
import re
import socket
import time
from http.client import HTTPSConnection
from urllib.parse import parse_qsl, urlsplit

from . import uk_scan
from .discovery import canonical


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

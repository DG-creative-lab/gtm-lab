"""Read-only product page transport. No ambient credentials, scripts or redirects."""

import ipaddress
import socket
import time
from http.client import HTTPSConnection
from urllib.parse import urlsplit

from gtm_lab.plugins.ai_visibility.commerce.links import product_link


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


def fetch(url, *, validate=product_link):
    u = urlsplit(validate(url))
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
                if len(body) > 2500000 or time.monotonic() - start > 12:
                    raise ValueError("Page limit")
            return body.decode("utf-8", errors="replace")
    finally:
        conn.close()

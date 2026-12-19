"""OpenRouter PKCE. Only an opaque tab handle leaves the process after exchange."""

import asyncio
import base64
import hashlib
import re
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx2 as httpx
from fastapi import HTTPException
from fastapi.responses import HTMLResponse

CALLBACK = "/openrouter/callback/{channel}"
OPENROUTER_SPENDING = (
    "This request exceeds the OpenRouter key’s remaining spending limit. "
    "Check the key’s budget or switch to Offline."
)


def key_limit(body, *, provider_code=None):
    code = "openrouter_key_limit"
    if provider_code == code:
        return True
    if not isinstance(body, dict):
        return False
    details = body.get("error", body)
    if not isinstance(details, dict):
        return False
    metadata = details.get("metadata")
    return details.get("code") == code or (
        isinstance(metadata, dict) and metadata.get("limit_source") == code
    )


def model_key_limit(error, route):
    return route == "openrouter" and key_limit(
        getattr(error, "body", None), provider_code=getattr(error, "provider_error_code", None)
    )


def callback():
    # Strict cookies may be absent on the cross-site navigation. This public page
    # only relays a one-use code. The original, authenticated tab completes PKCE.
    nonce = secrets.token_urlsafe(24)
    return HTMLResponse(
        """<!doctype html><meta charset="utf-8"><title>GTM Lab · OpenRouter</title>
        <p>Return to GTM Lab. You can close this window.</p>
        <script nonce="NONCE">
        const params = new URLSearchParams(location.search);
        history.replaceState(null, "", location.pathname);
        const id = location.pathname.split("/").pop();
        if (/^[A-Za-z0-9_-]{22}$/.test(id)) {
          const channel = new BroadcastChannel("gtm-openrouter-" + id);
          const valid = !params.has("error") && params.getAll("code").length === 1
            && params.getAll("state").length === 1;
          channel.postMessage({state: params.get("state"), code: valid ? params.get("code") : null});
          channel.close();
        }
        window.close();
        </script>""".replace("NONCE", nonce),
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": (
                f"default-src 'none'; script-src 'nonce-{nonce}'; frame-ancestors 'none'; "
                "form-action 'none'; base-uri 'none'"
            ),
        },
    )


async def exchange(code, verifier):
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False, trust_env=False) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/auth/keys",
                json={"code": code, "code_verifier": verifier, "code_challenge_method": "S256"},
            )
            if response.status_code == 200 and len(response.content) <= 65536:
                data = response.json()
                key = data.get("key") if isinstance(data, dict) else None
                if isinstance(key, str) and re.fullmatch(r"sk-or-v1-[A-Za-z0-9_-]{32,256}", key):
                    return key
    except (httpx.HTTPError, ValueError):
        pass
    raise HTTPException(400, "OpenRouter connection failed. Please reconnect.")


@dataclass(repr=False)
class Entry:
    owner: str
    expires: float
    state: str | None
    secret: str


class Connections:
    """One ASGI loop per process. Never share credentials across reviewer logins."""

    def __init__(self):
        self.entries = {}

    def _save(self, owner, state, secret, seconds):
        handle = secrets.token_urlsafe(32)
        self.entries[handle] = Entry(owner, time.monotonic() + seconds, state, secret)
        asyncio.get_running_loop().call_later(seconds, self.entries.pop, handle, None)
        return handle

    def begin(self, owner, origin):
        if len(self.entries) >= 128 or sum(e.owner == owner for e in self.entries.values()) >= 8:
            raise HTTPException(429, "Too many open connections. Try again later.")
        verifier = secrets.token_urlsafe(32)
        state = secrets.token_urlsafe(32)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        params = urlencode(
            {
                # A denial can omit state. Use a separate channel to notify only its tab.
                "callback_url": origin + CALLBACK.format(channel=secrets.token_urlsafe(16)),
                "state": state,
                "code_challenge": challenge.rstrip(b"=").decode(),
                "code_challenge_method": "S256",
                "limit": "1",
                "expiration": "1-hour",
            }
        )
        return {
            "ticket": self._save(owner, state, verifier, 600),
            "url": "https://openrouter.ai/auth?" + params,
        }

    def _entry(self, owner, handle):
        entry = self.entries.get(handle)
        if not entry or entry.owner != owner or entry.expires <= time.monotonic():
            raise HTTPException(410, "Connect OpenRouter again.")
        return entry

    async def complete(self, owner, ticket, state, code):
        entry = self._entry(owner, ticket)
        if (
            not entry.state
            or not state
            or state != entry.state
            or not re.fullmatch(r"[a-zA-Z0-9._~-]{1,1024}", code)
        ):
            raise HTTPException(400, "Invalid OpenRouter response.")
        # Claim before awaiting the network. Cancellation or logout during exchange
        # drops the ticket and prevents a late response from reattaching a key.
        entry.state = None
        verifier, entry.secret = entry.secret, ""
        try:
            key = await exchange(code, verifier)
            self._entry(owner, ticket)
            return {"handle": self._save(owner, "", key, 3600)}
        finally:
            self.entries.pop(ticket, None)

    def key(self, owner, handle):
        entry = self._entry(owner, handle)
        if entry.state != "":
            raise HTTPException(410, "Finish connecting OpenRouter first.")
        return entry.secret

    def forget(self, owner, handle=None):
        for token, entry in list(self.entries.items()):
            if entry.owner == owner and (handle is None or handle == token):
                del self.entries[token]

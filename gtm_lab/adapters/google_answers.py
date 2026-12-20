"""Opt-in UK SerpApi samples. Raw payloads, credentials and tokens stay out of the ledger."""

import json
import re
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, build_opener

from gtm_lab.plugins.ai_visibility.collection import MODE, OVERVIEW, suggest
from gtm_lab.plugins.ai_visibility.discovery import canonical
from gtm_lab.plugins.ai_visibility.identity import listings


class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(parameters, key):
    url = "https://serpapi.com/search.json?" + urlencode({**parameters, "api_key": key})
    try:
        with build_opener(StopRedirect).open(url, timeout=35) as response:
            body = response.read(2000001)
        if len(body) > 2000000:
            raise ValueError
        return json.loads(body)
    except (OSError, ValueError, RecursionError):
        raise ValueError("Provider request failed. Check your quota or try an export.") from None


def metadata(payload):
    if not isinstance(payload, dict) or payload.get("error"):
        raise ValueError("The provider reported a retrieval error.")
    meta = payload.get("search_metadata")
    if (
        not isinstance(meta, dict)
        or meta.get("status") != "Success"
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(meta.get("id", "")))
    ):
        raise ValueError("Expected a successful SerpApi result with a search ID.")
    return meta


def snippets(blocks, depth=0):
    if not isinstance(blocks, list) or depth > 6:
        return
    for block in blocks:
        if not isinstance(block, dict):
            continue
        for key in ("title", "snippet"):
            if isinstance(block.get(key), str):
                yield block[key]
        for key in ("list", "text_blocks", "items"):
            yield from snippets(block.get(key), depth + 1)


def sample(study, task_id, task, raw="", key=""):
    surface = task["surface"]
    if surface not in (MODE, OVERVIEW):
        raise ValueError("Choose a Google task for provider collection.")
    engine = "google_ai_mode" if surface == MODE else "google"
    if raw:
        if len(raw.encode()) > 2000000:
            raise ValueError("Use a single export under 2 MB.")
        try:
            payload = json.loads(raw)
        except (ValueError, RecursionError):
            raise ValueError("Invalid JSON export.") from None
    else:
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", key):
            raise ValueError("Enter a SerpApi key for this request.")
        payload = request(
            {
                "engine": engine,
                "q": task["prompt"],
                "gl": "uk",
                "hl": "en",
                "location": "London, England, United Kingdom",
                "device": "desktop",
            },
            key,
        )
    meta = metadata(payload)
    params = payload.get("search_parameters")
    if (
        not isinstance(params, dict)
        or params.get("engine") != engine
        or params.get("q") != task["prompt"]
    ):
        raise ValueError("The export must match this exact Google experience and question.")
    if params.get("gl") not in ("uk", "gb") or params.get("hl") != "en":
        raise ValueError("Use a UK English search export.")
    try:
        stamp = datetime.strptime(meta["created_at"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=UTC)
    except (KeyError, TypeError, ValueError):
        raise ValueError("Missing or invalid provider timestamp.") from None
    if stamp > datetime.now(UTC):
        raise ValueError("Future provider timestamp.")
    content = payload if surface == MODE else payload.get("ai_overview")
    child = None
    if isinstance(content, dict) and content.get("page_token") and not content.get("text_blocks"):
        if raw:
            raise ValueError(
                "This export only contains a continuation token. Use an inline result or run a fresh UK search."
            )
        extra = request({"engine": "google_ai_overview", "page_token": content["page_token"]}, key)
        child = metadata(extra)["id"]
        content = extra.get("ai_overview")
        if not content:
            raise ValueError("The follow-up panel could not be read.")
    if content is None and surface == OVERVIEW and payload.get("organic_results"):
        content = {}
        representation = "no_panel"
    elif (
        surface == MODE
        and payload.get("quick_results")
        and not payload.get("text_blocks")
        and not payload.get("reconstructed_markdown")
    ):
        representation = "web_results_only"
    else:
        representation = "partial_snippets"
    if not isinstance(content, dict) or content.get("error"):
        raise ValueError("Unsupported provider result.")
    text = content.get("reconstructed_markdown")
    if isinstance(text, str) and text.strip():
        representation = "markdown"
    else:
        text = "\n".join(snippets(content.get("text_blocks")))
    if not text.strip() and representation == "partial_snippets":
        raise ValueError("Missing AI content. No absence finding was recorded.")
    if len(text) > 32000:
        raise ValueError("Answer exceeds 32,000 characters.")
    sources = []
    references = content.get("references")
    for ref in (references if isinstance(references, list) else [])[:40]:
        if isinstance(ref, dict) and isinstance(ref.get("link"), str):
            try:
                sources.append(canonical(ref["link"]))
            except ValueError:
                pass
    row = {
        "origin": "serpapi",
        "surface": surface,
        "search": meta["id"],
        "child": child,
        "prompt": task["prompt"],
        "task": task_id,
        "observed_at": stamp.isoformat(),
        "text": text,
        "gl": params["gl"],
        "hl": "en",
        "location": str(params.get("location", ""))[:180],
        "representation": representation,
        "sources": sources,
        "slot": "serpapi:" + sha256(meta["id"].encode()).hexdigest(),
        "review": "pending",
        "revision": study.revision,
        "catalogue": study.board.stamp,
        "matches": suggest(text, listings(study.board), study.data.brief["brand"]),
    }
    encoded = json.dumps(row)
    if any(
        isinstance(v, str) and v and v in encoded
        for v in (key, params.get("api_key"), params.get("page_token"))
    ) or re.search(
        r"(?:api_key|page_token|access_token)=|sk-[a-zA-Z0-9_-]{20,}", encoded, re.IGNORECASE
    ):
        raise ValueError("Remove secrets and transient links from the export.")
    return row

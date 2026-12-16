"""Import exported SerpApi Google AI Mode answers. No network or credential needed."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path


def parse_serpapi(source: Path):
    if source.stat().st_size > 2_000_000:
        raise ValueError("Expected a single Google AI Mode JSON response under 2MB")
    body = json.loads(source.read_text(encoding="utf-8"))
    params, meta = body["search_parameters"], body["search_metadata"]
    if params.get("engine") != "google_ai_mode" or meta["status"] != "Success" or body.get("error"):
        raise ValueError("Expected a successful Google AI Mode response")
    stamp = datetime.strptime(meta["created_at"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=UTC)
    if stamp > datetime.now(UTC):
        raise ValueError("Invalid capture date")
    # Deliberately do not persist request URLs or raw provider envelopes.
    text = body.get("reconstructed_markdown") or "\n".join(
        row.get("snippet", "") for row in body.get("text_blocks", []) if isinstance(row, dict)
    )
    if not all(isinstance(v, str) and v.strip() for v in [text, meta["id"], params["q"]]):
        raise ValueError("Incomplete answer")
    if len(text) > 32000 or len(params["q"]) > 2000:
        raise ValueError("Response exceeds import bounds")
    return {
        "origin": "serpapi",
        "surface": "Google AI Mode",
        "search": meta["id"],
        "observed_at": stamp.isoformat(),
        "prompt": params["q"],
        "text": text,
        "location": params.get("location"),
        "gl": params.get("gl"),
        "hl": params.get("hl"),
        "representation": "markdown" if body.get("reconstructed_markdown") else "partial_snippets",
        "sources": [
            r["link"]
            for r in body.get("references", [])
            if isinstance(r, dict)
            and isinstance(r.get("link"), str)
            and r["link"].startswith("https://")
        ][:40],
        "slot": "serpapi:" + sha256(meta["id"].encode()).hexdigest(),
        "review": "pending",
    }

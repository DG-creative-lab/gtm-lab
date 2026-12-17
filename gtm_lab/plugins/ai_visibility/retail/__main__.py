"""Operator-only live discovery. Scoring is a separate process."""

import argparse
import asyncio
import json
from pathlib import Path

from gtm_lab.adapters.models import live
from gtm_lab.server import personal_key

from . import adaptive
from .agent import Brief, investigate, retailer_session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-paid", action="store_true", required=True)
    parser.add_argument(
        "--saved-search",
        type=Path,
        help="Restrict searches to one saved result. Listing reads remain live.",
    )
    parser.add_argument(
        "--adaptive",
        action="store_true",
        help="Use live Sous Chef navigation and report sample coverage.",
    )
    args = parser.parse_args()
    brief = Brief.model_validate_json(args.brief.read_text())
    if args.adaptive and (args.saved_search or brief.retailer != "Sous Chef UK"):
        parser.error("Adaptive discovery requires live Sous Chef UK")
    session = (
        adaptive.Session(brief)
        if args.adaptive
        else retailer_session(
            brief, json.loads(args.saved_search.read_text()) if args.saved_search else None
        )
    )
    key = personal_key()
    if not key:
        parser.error("Personal connection unavailable.")
    model = live("openai", key=key)
    with args.output.open("x") as out:
        record = asyncio.run(investigate(brief, model, session))
        json.dump(record, out, indent=2, ensure_ascii=False)
        out.write("\n")
    print(
        record["status"],
        record.get("error", ""),
        len(record["calls"]),
        "model responses",
        len(record["searches"]),
        "searches",
        len(record["pages"]),
        "inspected",
    )
    if record["status"] != "complete":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

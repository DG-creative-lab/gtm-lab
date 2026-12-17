"""Operator-only live discovery. Scoring is a separate process."""

import argparse
import asyncio
import json
from pathlib import Path

from gtm_lab.adapters.models import live
from gtm_lab.server import personal_key

from .agent import Brief, investigate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-paid", action="store_true", required=True)
    args = parser.parse_args()
    brief = Brief.model_validate_json(args.brief.read_text())
    key = personal_key()
    if not key:
        parser.error("Personal connection unavailable.")
    model = live("openai", key=key)
    with args.output.open("x") as out:
        record = asyncio.run(investigate(brief, model))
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

"""Reduce two digest-matched ten-pack pages to the same public selector list."""

import json
import re
from hashlib import sha256
from pathlib import Path
from sys import argv

from gtm_lab.plugins.ai_visibility import merchant_pages as pages
from gtm_lab.plugins.ai_visibility.experiments import diagnosis


def catalogue(folder):
    archive, _ = diagnosis.verified()
    previous = None
    for arm, filename in (("shared", "grind"), ("house", "variant")):
        raw = (folder / (filename + ".html")).read_bytes()
        if sha256(raw).hexdigest() != archive["pages"][arm]["digest"]:
            raise ValueError("Unexpected capture")
        doc = pages.Document()
        doc.feed(raw.decode())
        doc.close()
        _, products, _, _ = pages.identify(doc, "grind")
        rows = []
        for p in products:
            offer = p["offers"]
            url = p["url"]
            match = re.fullmatch(re.escape(pages.TASTER) + r"\?variant=(\d+)", url)
            if not match or offer["url"] != url or not p["name"].startswith("10 Pod Box - "):
                raise ValueError("Unexpected product or selector")
            rows.append(
                {
                    "name": p["name"].removeprefix("10 Pod Box - "),
                    "id": match[1],
                    "sku": p["sku"],
                    "available": {
                        "https://schema.org/InStock": True,
                        "https://schema.org/OutOfStock": False,
                    }[offer["availability"]],
                }
            )
        if previous is not None and rows != previous:
            raise ValueError("Archived offers disagree")
        previous = rows
    return {
        "sources": [archive["pages"][key]["digest"] for key in ("shared", "house")],
        "variants": previous,
    }


if __name__ == "__main__":
    print(json.dumps(catalogue(Path(argv[1])), indent=2))

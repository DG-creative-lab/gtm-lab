"""Extract only product state from the two dated captures, without executing merchant scripts."""

import json
import re
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from sys import argv

from gtm_lab.plugins.ai_visibility import merchant_pages as pages
from gtm_lab.plugins.ai_visibility.experiments import storefront, variant_probe

SOURCE = storefront.ROOT / "data/examples/uk-merchant-pages.json"
ARCHIVE = SOURCE.with_name("grind-initial-state.json")


class Controls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.selected = []
        self.names = []
        self.inputs = []
        self.variants = []
        self.main = False
        self.note = False
        self.script = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "main":
            self.main = True
        if not self.main:
            return
        if tag == "button" and "blend-dot" in a and "is-selected" in (a.get("class") or "").split():
            self.selected.append(a["data-blend"])
        if tag == "input" and "product-variant-input" in a and a.get("name") == "variant_id":
            self.inputs.append(a["value"])
        if tag == "strong" and "blend-step-note-name" in a:
            self.note = True
        if tag == "script":
            self.script = True

    def handle_endtag(self, tag):
        if tag == "strong":
            self.note = False
        if tag == "script":
            self.script = False
        if tag == "main":
            self.main = False

    def handle_data(self, data):
        if self.note and data.strip():
            self.names.append(data.strip())
        if self.script:
            for raw in re.findall(
                r"^\s*window\.theme\.currentVariant\s*=\s*(\{.+\});\s*$", data, re.MULTILINE
            ):
                self.variants.append(json.loads(raw))


def extract(raw, reference):
    if sha256(raw).hexdigest() != reference["digest"]:
        raise ValueError("Capture does not match the dated reference.")
    html = raw.decode()
    doc = pages.Document()
    doc.feed(html)
    doc.close()
    controls = Controls()
    controls.feed(html)
    controls.close()
    (selected,), (label,), (field,), (theme,) = (
        controls.selected,
        controls.names,
        controls.inputs,
        controls.variants,
    )
    if not variant_probe.corroborated(html, ["house", "dark"]):
        raise ValueError("Missing ten-pack selectors.")
    _, products, _, _ = pages.identify(doc, "grind")
    buy = pages.buy_target(doc, products)
    if buy != reference["buy"]:
        raise ValueError("Buy target changed.")
    digest = reference["digest"]
    return {
        "digest": digest,
        "buy": buy.split(" · ")[0],
        "button": selected,
        "label": label,
        "input": field,
        "theme": str(theme["id"]),
        "sku": theme["sku"],
        "blend": theme["title"],
    }


def summarise(folder):
    source = json.loads(SOURCE.read_text())
    return {
        "date": source["checked"][:10],
        "pages": {
            key: extract((folder / (filename + ".html")).read_bytes(), source["pages"][filename])
            for key, filename in (("shared", "grind"), ("house", "variant"))
        },
    }


if __name__ == "__main__":
    print(json.dumps(summarise(Path(argv[1])), indent=2))

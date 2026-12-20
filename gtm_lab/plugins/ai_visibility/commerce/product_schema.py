"""Only inspect embedded data. Never run scripts or follow schema links."""

import json
from html.parser import HTMLParser


class Extract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.schemas = []
        self.in_schema = False
        self.product_data = []
        self.in_next = False
        self.headings = []
        self.links = []
        self.skip = 0
        self.heading = False

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not self.skip:
            self.in_next = dict(attrs).get("id") == "__NEXT_DATA__"
        if tag == "script" and not self.skip and dict(attrs).get("type") == "application/ld+json":
            self.in_schema = True
        if tag in {"style", "script", "template", "noscript", "svg"}:
            self.skip += 1
        if self.skip:
            return
        if tag == "a" and (href := dict(attrs).get("href")) and len(self.links) < 1000:
            self.links.append(href)
        if tag in {"h1", "title"}:
            self.heading = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_schema = False
            self.in_next = False
        if tag in {"style", "script", "template", "noscript", "svg"}:
            self.skip = max(0, self.skip - 1)
        if tag in {"h1", "title"}:
            self.heading = False

    def handle_data(self, data):
        if self.in_next or (self.skip and "Shopify.current_product = Object.assign" in data):
            self.product_data.append(data)
        if self.in_schema and len(data) < 500000:
            self.schemas.append(data)
        if not self.skip:
            self.text.append(data)
            if self.heading:
                self.headings.append(data)


class Document(Extract):
    def __init__(self):
        super().__init__()
        self.relations = {"canonical": set(), "buy": set(), "ucp": set()}
        self.product_segments = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not self.skip:
            self.in_script = True
        if tag == "link" and not self.skip:
            a = dict(attrs)
            for rel in (a.get("rel") or "").lower().split():
                if rel in self.relations and a.get("href"):
                    self.relations[rel].add(a["href"])
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False
        super().handle_endtag(tag)

    def handle_data(self, data):
        if self.in_script and data.lstrip().startswith("self.__next_f.push("):
            self.product_segments.append(data)
        super().handle_data(data)


def objects(value):
    items = value if isinstance(value, list) else [value]
    return [x for x in items[:100] if isinstance(x, dict)]


def nodes(schemas):
    for raw in schemas[:20]:
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        for node in objects(data):
            yield from objects(node.get("@graph", node))


def document_objects(doc):
    """Include graph containers as well as their children for identity resolution."""
    for raw in doc.schemas:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for node in data if isinstance(data, list) else [data]:
            if isinstance(node, dict):
                yield node
                if isinstance(node.get("@graph"), list):
                    yield from (n for n in node["@graph"] if isinstance(n, dict))

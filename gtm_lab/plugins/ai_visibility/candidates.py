"""Bounded discovery from unbranded category and search links. No customer transcripts."""

import json
import re
from collections import defaultdict
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

from . import retrieval, validation
from .discovery import canonical
from .uk_scan import Extract

CATALOGUE = validation.LOCK.with_name("uk-candidate-sources.json")
INDEXES = {
    "MaxiCoffee category": "https://www.maxicoffee.com/en-gb/nespresso-decaf-pods-c-2135/",
    "Chimney Fire category": "https://chimneyfirecoffee.com/collections/decaf-collection",
}
QUERIES = {
    "Alternatives": "Nespresso Original decaf pods 10 UK single pack under £6",
    "Specialists": "UK home compostable decaf coffee pods compatible Original ten pods single box UK under £6 compostable",
    "MaxiCoffee": "site:maxicoffee.com/en-gb Nespresso original compatible pods decaf 10 UK capsules selection",
}


def extract(index, html):
    page = Extract()
    page.feed(html)
    urls = []
    for href in page.links:
        try:
            url = canonical(urljoin(index, href))
        except ValueError:
            continue
        if urlsplit(url).netloc == urlsplit(index).netloc and product_path(url):
            urls.append(url)
    return list(dict.fromkeys(urls))[:100]


def product_path(url):
    u = urlsplit(url)
    return (
        u.hostname == "www.maxicoffee.com" and re.fullmatch(r"/en-gb/[\w-]+-p-\d+\.html", u.path)
    ) or (u.hostname == "chimneyfirecoffee.com" and re.fullmatch(r"/products/[\w-]+", u.path))


def screen(url):
    """URL wording qualifies a lead for review only, never a product for ranking."""
    path = urlsplit(url).path.lower()
    if "grind" in path or "vertuo" in path or "subscription" in path:
        return False
    if not re.search(r"decaf|deca-|dek", path) or not re.search(r"nespresso|pods?|capsules?", path):
        return False
    packs = re.findall(r"(?:^|/|[-_]x-?)(\d+)(?=-)", path)
    return all(n == "10" for n in packs)


def inventory(feeds):
    found = defaultdict(set)
    for source, urls in feeds.items():
        for raw in urls:
            try:
                url = canonical(raw)
            except ValueError:
                continue
            if screen(url):
                found[url].add(source)
    return {url: sorted(found[url]) for url in sorted(found, key=lambda u: (-len(found[u]), u))}


def decision(row):
    if row["machine"] != "Original":
        return "Confirm Original compatibility"
    if not row["decaf"] or row["currency"] != "GBP" or not row["single"]:
        return "Check decaf, currency and one-off order"
    return retrieval.blocked(row)


def discover(snapshot, base, extra=()):
    feeds = {**snapshot["feeds"], "Project leads": extra}
    found = inventory(feeds)
    known = {o["url"] for o in base["offers"].values()}
    additions = []
    ids = set(base["offers"])
    for row in snapshot["reviews"]:
        url = row["url"]
        if url not in found or url in known:
            continue
        if row["id"] in ids or not product_path(url):
            raise ValueError("Conflicting product identity or merchant")
        ids.add(row["id"])
        known.add(url)
        additions.append({**row, "via": found[url], "hold": decision(row)})
    return {
        "reviewed": snapshot["reviewed"],
        "queries": QUERIES,
        "indexes": INDEXES,
        "products": additions,
        "pending": [{"url": url, "via": via} for url, via in found.items() if url not in known],
        "matched": len(found),
    }


def expanded(data, base):
    offers = base["offers"].copy()
    patterns = base["patterns"].copy()
    for row in data["products"]:
        patterns[row["id"]] = row["pattern"]
        offers[row["id"]] = {
            **row,
            "availability": "Pending" if row["hold"] else row["availability"],
        }
    return {**base, "offers": offers, "patterns": patterns}


def orders(panel, home):
    return {
        k: retrieval.rank(panel["offers"].values(), rule["rules"][:-2], home)[:3]
        for k, rule in panel["strategies"].items()
    }


def snapshot():
    return json.loads(CATALOGUE.read_text())


LOCK = CATALOGUE.with_name("candidate-forecast-v2.json")


def frozen():
    wave = json.loads(LOCK.read_text())
    seal = wave.pop("digest")
    if validation.digest(wave) != seal or wave["control"] != validation.frozen()["digest"]:
        raise ValueError("Candidate forecast integrity check failed")
    return {**wave, "digest": seal}


def experiments():
    return {
        q["id"]: {
            "surface": validation.SURFACE,
            "track": validation.TRACK,
            "case": "1" if q["home"] else "0",
            "label": q["label"],
            "prompt": q["prompt"],
            "fit": "Fits",
            "repeat": 1,
            "guidance": "Candidate test. Start a new signed-out ChatGPT conversation with Search. Capture the first answer and all ranked organic recommendations. No retries.",
        }
        for q in frozen()["questions"]
    }


def check_time(wave, at):
    if not datetime.fromisoformat(wave["sealed_at"]) < at <= datetime.now(UTC):
        raise ValueError("Answer must follow the candidate freeze.")


def score(wave, answers):
    """Both arms see identical observations. Preserve unrecognised and absent slots."""
    runs = []
    for key, strategy in wave["strategies"].items():
        result = {"id": key, "name": strategy["name"]}
        for arm in ("original", "expanded"):
            totals = defaultdict(int)
            for home, lines in answers:
                order = wave["orders"][arm]["home" if home else "plain"][key]
                actual = validation.classify(lines, wave)
                for metric, n in validation.score(order, actual).items():
                    totals[metric] += n
            result[arm] = dict(totals)
        runs.append(result)
    return runs

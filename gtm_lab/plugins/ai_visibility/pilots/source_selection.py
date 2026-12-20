"""Select and verify sources for the retail identity gap in a Grind UK project."""

import asyncio
import re
from datetime import UTC, datetime
from functools import partial
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

from gtm_lab.harness.planner import READS
from gtm_lab.harness.ports import Capability
from gtm_lab.harness.skills import Skill, index_skills

from .. import identity, merchant_pages, uk_scan
from ..commerce.product_schema import document_objects as objects
from ..decisions import digest
from . import research
from .coffee import decaf_conflict, pack_text

DIRECTORY = uk_scan.INDEXES[1]
RETAILERS = {"www.waitrose.com": "Waitrose", "www.ocado.com": "Ocado", "peeko.co.uk": "Peeko"}
PACK_NUMBERS = {
    name: number
    for number, name in enumerate(
        (
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        )
    )
}
PACK_NUMBERS.update(
    {
        "thirty": 30,
        "forty": 40,
        "fifty": 50,
        "sixty": 60,
        "seventy": 70,
        "eighty": 80,
        "ninety": 90,
        "hundred": 100,
    }
)
QUESTION = "Can two UK retailer sites corroborate the same Grind House Decaf ten-pack barcode today? Choose which sources to investigate and stop when there is enough evidence for an identity review."
SKILLS = index_skills(
    Path(__file__).parents[1] / "skills",
    (
        Skill(
            id="source_selection",
            label="Research strategy and source selection",
            description="Select independent retailer evidence and close the trade item identity gap.",
        ),
    ),
)
GUIDE = """Choose the most useful direct sources or discover alternatives. No prescribed first step.
The objective is two distinct retailer sites showing the reviewed House Decaf ten-pack barcode in fresh product records. Prior reviews guide selection only. A directory can reveal new tools but never confirms a barcode. A sold-out listing can identify a product.
After each observation, reconsider the gap and available tools. Use only listed IDs. Plan at most one page per site. A blocked or inconclusive site contributes zero. Try a different site if available. Avoid unnecessary directory reads.
Stop immediately for conflict (decision 'reconcile') or two verified sites ('corroborated'). Otherwise continue until no tools or reads remain, then choose 'partial' for one verified site or 'unknown' for zero. Cite every completed check, including failures. No stock, delivery, compatibility or ranking claims."""
HANDOFF = {
    "corroborated": (
        "Review the retail match",
        "Compare the linked records in Product matching before grouping the listings.",
    ),
    "reconcile": (
        "Hold the match",
        "Check the conflicting listing against packaging or the supplier record before grouping products.",
    ),
    "partial": (
        "Find a second source",
        "Ask another retailer for the exact blend, count and barcode before grouping the listings.",
    ),
    "unknown": (
        "Request product records",
        "Ask the supplier and retailers for a pack image or product record with the barcode.",
    ),
}


def retailer(url):
    if not uk_scan.permitted(url):
        return None
    path = urlsplit(url).path
    if not all(
        re.search(pattern, path)
        for pattern in (r"\bgrind\b", r"\bdecaf(?:feinated)?\b", r"\bpods?\b")
    ):
        return None
    return RETAILERS.get(urlsplit(url).netloc)


def reference(study, board=None):
    """Only reviewed retail identity may anchor the comparison. Never accept a model's GTIN."""
    if not research.eligible(study):
        return ""
    rows = [
        r
        for r in identity.listings(board if board is not None else study.board)
        if retailer(r["url"])
        and r["kind"] == "Retailer"
        and r["blend"] == "House decaf"
        and r["pack"] == 10
        and r["gtin"]
    ]
    keys = {identity.gtin_key(r["gtin"]) for r in rows}
    if len(keys) != 1 or any(r["conflict"] for r in rows):
        return ""
    return rows[0]["gtin"]


def primary_codes(doc, url):
    # Bind every identifier to the requested product. Never scan raw text for numbers.
    codes = {code for raw in doc.product_data for code in uk_scan.primary_barcodes(url, [raw])}
    names = []
    for item in objects(doc):
        if item.get("@type") != "Product" or item.get("url") != url:
            continue
        name = str(item.get("name", "")).casefold()
        names.append(name)
        for key in ("gtin", "gtin8", "gtin12", "gtin13", "gtin14"):
            if item.get(key):
                if not isinstance(item[key], str):
                    raise ValueError("Ambiguous barcode")
                codes.add(identity.validate_gtin(item[key]))
    return codes, names


def classify(doc, url, gtin, reviewed):
    heading = " ".join(doc.headings).casefold()
    codes, names = primary_codes(doc, url)
    keys = {identity.gtin_key(c) for c in codes}
    if not keys:
        return "unverified", "No usable barcode bound to this product."
    if len(keys) > 1:
        return "conflict", "Multiple barcodes were attached to this listing."
    code = next(iter(keys))
    if code != identity.gtin_key(gtin):
        state = "conflict" if reviewed else "different"
        return state, f"The listing gives a different barcode ({code})."
    # A matching barcode cannot override explicit contradictions in product wording.
    for text in [heading, *names]:
        quantity = research.normalise_product_quantity(pack_text(text))
        quantity = re.sub(
            r"\b(ten|twenty|thirty)(?=[ -]+(?:pods?|capsules?|packs?)\b)",
            lambda m: {"ten": "10", "twenty": "20", "thirty": "30"}[m[1]],
            quantity,
        )
        sizes, bundle = merchant_pages.pack_evidence(quantity)
        counts = re.findall(r"\b(?:pack|box) of (\d{1,4}|" + "|".join(PACK_NUMBERS) + r")\b", text)
        sizes.update(int(count) if count.isdigit() else PACK_NUMBERS[count] for count in counts)
        if (
            re.search(r"\bdark\b", text)
            or bundle
            or any(size != 10 for size in sizes)
            or decaf_conflict(text, "")
        ):
            return "conflict", "The barcode matches but the blend, caffeine or count conflicts."

    def relevant(text):
        return all(
            re.search(pattern, text)
            for pattern in (r"\bgrind\b", r"\bdecaf(?:feinated)?\b", r"\b(?:pods?|capsules?)\b")
        )

    if not relevant(heading) or any(not relevant(name) for name in names):
        return "unverified", "The product wording did not establish Grind decaf pods."
    return "verified", f"Product record matches reviewed barcode {gtin}."


def inspect(url, gtin, reviewed, reader):
    site = retailer(url)
    if not site and url != DIRECTORY:
        raise ValueError("Outside source selection")
    row = {
        "url": url,
        "site": site or "All Decaf",
        "at": datetime.now(UTC).isoformat(),
        "state": "blocked",
    }
    try:
        html = reader(url)
        row["digest"] = sha256(html.encode()).hexdigest()
        doc = uk_scan.Extract()
        doc.feed(html)
        doc.close()
        title = " ".join(doc.headings).strip()
        if not title or re.search(
            "access denied|are you human|just a moment|captcha|not found", title, re.IGNORECASE
        ):
            raise ValueError("Unreadable")
        if site:
            row["state"], row["answer"] = classify(doc, url, gtin, reviewed)
        else:
            row.update(state="directory", links=[u for u in uk_scan.links(url, doc) if retailer(u)])
    except HTTPError as exc:
        exc.close()
        row["answer"] = f"HTTP {exc.code}. No usable evidence."
    except (OSError, HTTPException, ValueError, TypeError, AssertionError, RecursionError):
        row["answer"] = "Could not verify this page. No usable evidence."
    return row


def status(rows):
    sites = sorted({r["site"] for r in rows if r["state"] == "verified"})
    if any(r["state"] == "conflict" for r in rows):
        return "reconcile", sites
    return ("corroborated" if len(sites) >= 2 else "partial" if sites else "unknown"), sites


class SourceSelection:
    mode = "selection"
    safety_checks = ()  # This source identity mission does not issue campaign handoffs.
    skills = SKILLS
    decisions = frozenset(HANDOFF)
    handbook = GUIDE

    def __init__(self, plugin, question, *, reader=None):
        self.plugin = plugin
        self.question = question
        self.gtin = reference(plugin.study)
        if not self.gtin:
            raise ValueError("Review a unique UK House Decaf ten-pack barcode first.")
        self.reader = reader or uk_scan.fetch
        board = plugin.study.board
        self.context = {
            "shopper": "UK shopper seeking ten Grind House Decaf pods",
            "reviewed_barcode": self.gtin,
            "required_sites": 2,
        }
        self.snapshot = digest(
            [plugin.study.project, plugin.study.revision, board.stamp, self.context, GUIDE]
        )
        self.tools = {}
        self.routes = {}
        self.seen = {}
        self.excluded = set()
        for page in board.pages:
            if not retailer(page.url):
                continue
            f = page.finding
            if f and (
                f.kind != "Retailer"
                or f.match == "Different product"
                or f.pack not in (10, None)
                or any(
                    v.blend == "Dark decaf"
                    or (v.gtin and identity.gtin_key(v.gtin) != identity.gtin_key(self.gtin))
                    for v in f.variants
                )
            ):
                self.excluded.add(page.url)
                continue
            known = bool(
                f and f.pack == 10 and any(v.blend == "House decaf" and v.gtin for v in f.variants)
            )
            self.add(page.url, "Reviewed barcode" if known else "Unconfirmed listing", known)
        self.add(DIRECTORY, "Discover retailer links", False)

    def add(self, url, reason, known):
        site = retailer(url) or "All Decaf"
        key = "directory" if url == DIRECTORY else "check_" + site.lower()
        count = sum(x["site"] == site for x in self.routes.values())
        if count:
            key += f"_{count + 1}"
        self.routes[key] = {"site": site, "url": url, "basis": reason, "reviewed": known}
        self.tools[key] = Capability(
            key,
            f"{site} · {reason}. {url}",
            partial(asyncio.to_thread, inspect, url, self.gtin, known, self.reader),
            "source_selection",
        )
        return key

    def observe(self, name, data):
        route = self.routes[name]
        data["basis"] = route["basis"]
        data["objective"] = (
            "Discover alternative listings"
            if name == "directory"
            else "Corroborate on another site"
            if status(self.seen.values())[1]
            else "Establish a current barcode match"
        )
        self.seen[name] = data
        visited = {r["site"] for r in self.seen.values()}
        if data["state"] == "directory":
            existing = {r["url"] for r in self.routes.values()} | self.excluded
            data["added"] = {}
            for url in data.pop("links"):
                if url not in existing and retailer(url) not in visited:
                    data["added"][self.add(url, "Found via All Decaf", False)] = url
            data["answer"] = (
                f"Found {len(data['added'])} new eligible retailer links. The directory supplies leads only."
            )
        # The planner holds this mission's tool dictionary for this turn only.
        for key in list(self.tools):
            if self.routes[key]["site"] in visited or (
                key == "directory" and set(RETAILERS.values()) <= visited
            ):
                del self.tools[key]
        code, sites = status(self.seen.values())
        data["matched"] = sites
        data["gap"] = max(0, 2 - len(sites))
        if code in ("reconcile", "corroborated"):
            self.tools.clear()
        return data

    def admissible(self, move, seen):
        if move.remaining:
            return len({self.routes[k]["site"] for k in move.remaining}) == len(move.remaining)
        return (not self.tools or len(seen) >= READS) and set(move.evidence) == seen.keys()

    def offline(self, seen):
        if not self.tools or len(seen) >= READS:
            return {"remaining": [], "decision": status(seen.values())[0], "evidence": list(seen)}

        def rank(k):
            row = self.routes[k]
            return (
                not row["reviewed"],
                k == "directory",
                row["basis"] != "Found via All Decaf",
                row["url"],
            )

        choices = {}
        for k in sorted(self.tools, key=rank):
            choices.setdefault(self.routes[k]["site"], k)
        gap = 2 - len(status(seen.values())[1])
        return {
            "remaining": list(choices.values())[: min(READS - len(seen), gap)],
            "decision": "continue",
            "evidence": [],
        }

    def conclude(self, code, evidence):
        expected, sites = status(evidence.values())
        if expected != code:
            return None
        title, action = HANDOFF[code]
        who = ", ".join(sites) if sites else "None"
        return {
            "decision": code,
            "owner": "Ecommerce lead",
            "title": title,
            "answer": f"{len(sites)} of 2 retailer sites corroborated {self.gtin} in this run ({who}). {action} Stock, fulfilment and AI visibility remain untested.",
        }

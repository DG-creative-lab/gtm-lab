"""Operator-started public research on one UK ten-pack. No caller-supplied URLs."""

import asyncio
import re
from datetime import UTC, datetime
from functools import partial
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError

from gtm_lab.harness.ports import Capability
from gtm_lab.harness.skills import Skill, index_skills

from . import merchant_pages, uk_scan
from .decisions import digest
from .experiments.landing import PLAN

SHARED = merchant_pages.TASTER
DECAF = merchant_pages.HOUSE
REGULAR = SHARED + "?variant=40922412351545"
ROUTES = {
    "shared_page": (
        SHARED,
        "Check the shared ten-pack page",
        "The proposed recommendation destination.",
    ),
    "decaf_page": (
        DECAF,
        "Check the House Decaf link",
        "Candidate destination for the same ten-pack.",
    ),
    "regular_page": (
        REGULAR,
        "Check the regular House link",
        "Negative control. It should point to regular House.",
    ),
    "repeat_shared": (
        SHARED,
        "Repeat the shared page",
        "One fresh request to check consistency after the first shared observation.",
    ),
}
QUESTION = "We think the shared ten-pack link takes a UK shopper to House Decaf. Test that assumption against the live HTML and decide which destination, if any, merits a browser test."
SKILLS = index_skills(
    Path(__file__).parent / "skills",
    (
        Skill(
            id="product_research",
            label="Public product research",
            description="Investigate SKU-specific HTML destinations and distinguish offer metadata from the HTML buy target.",
        ),
    ),
)
GUIDE = """Research the UK Grind House Decaf ten-pack destination. Test the shared page first.
Plan the smallest useful initial investigation. Reassess after each result. Use only necessary checks.
The offer is the product described. The buy target is the product behind the static HTML link.
A request is an observation, never a basket interaction. Cite all completed checks, including controls and repeats. Choose one outcome:
contrast — shared targets regular House and the Decaf link targets House Decaf.
aligned — both shared and Decaf target House Decaf.
mismatch — the Decaf link itself targets regular House.
unstable — the repeated shared target changed, the regular control targets Decaf or observed offer terms conflict.
unknown — a request failed or the page does not establish identity or target. Stop at a failed read.
A resolved comparison needs shared_page and decaf_page. An optional repeat_shared needs shared_page first.
Never treat shared and variant URLs as independent sellers, or HTML as the rendered selection."""


def shopper_product_conflict(text):
    """Check explicit shopper requirements, ignoring named comparison alternatives."""
    from .merchant_pages import pack_evidence
    from .retail.offer_terms import decaf_conflict

    # Permit short product descriptions while stopping at clause and shopper
    # words, so a count of people is not treated as a product quantity.
    modifier = (
        r"(?!(?:and|or|but|for|with|without|rather|than|instead|of|not|"
        r"people|person|shoppers?|customers?|buyers?|users?|want|wants|need|needs|"
        r"buy|buys|buying|compare|comparing|find|seeking|is|are|the|a|an)\b)"
        r"[^\W\d_]+(?:[-‐‑][^\W\d_]+)*"
    )

    def pack_details(value):
        # Keep a bounded set of product descriptors from separating a quantity
        # from its unit. Preserve the original text for caffeine checks.
        value = re.sub(
            rf"\b(\d+|ten|twenty|thirty)((?:[ -]+{modifier}){{1,6}})[ -]+(?=pods?\b|capsules?\b|packs?\b|boxes?\b)",
            r"\1 ",
            value,
        )
        value = re.sub(r"\bdecaf(?:feinated)?[ -]+", "", value)
        value = re.sub(r"\bbox of (?=(?:ten|10)\b)", "pack of ", value)
        value = re.sub(
            r"(?<=\bpack of )ten\b|\bten(?=[ -]+(?:packs?|pods?|capsules?)\b)", "10", value
        )
        value = re.sub(r"\btwenty(?=[ -]+(?:packs?|pods?|capsules?)\b)", "20", value)
        value = re.sub(r"\bthirty(?=[ -]+(?:packs?|pods?|capsules?)\b)", "30", value)
        value = re.sub(r"\b10[- ]packs\b", "10-pod boxes", value)
        value = re.sub(r"\bpacks(?=\s+of\b)", "boxes", value)
        return pack_evidence(value)

    text = text.casefold()
    alternative = r"\b(?:rather than|instead of|compared (?:with|to)|versus|vs|against)\b\.?"
    # Keep the remainder after a leading alternative's product, regardless of
    # how the shopper phrases the later request. If the alternative cannot be
    # identified, retain the clause so conflicting evidence is not erased.
    product = re.compile(
        r"\b(?:\d+|one|two|ten|twenty|thirty)(?:\s*[×x]\s*\d+)?"
        rf"(?:[ -]+{modifier}){{0,6}}[ -]+"
        r"(?:pods?|capsules?|packs?|boxes?)\b"
        rf"(?:\s+of\s+(?:\d+|ten|twenty|thirty)(?:(?:\s+{modifier}){{0,6}}\s+(?:pods?|capsules?))?)?"
        r"|\b(?:decaf(?:feinated)?|caffeinated|regular)[ -]+(?:coffee|pods?|capsules?)\b"
    )

    def remove_alternative(match):
        prefix = re.split(r"[,;.!?]", match.string[: match.start()])[-1]
        sizes, multiple = pack_details(prefix)
        if sizes or multiple:
            return " "
        named = product.search(match.group())
        return " " + match.group()[named.end() :] if named else match.group()

    text = re.sub(alternative + r"[^,;.!?]*", remove_alternative, text)
    comparison = re.search(r"\bcompar(?:e|ing|ison)\b([^,;.!?]*?)\b(?:with|and)\b[^,;.!?]*", text)
    if comparison and re.search(r"\b(?:\d+|ten|twenty|thirty|decaf\w*)\b", comparison[1]):
        text = text[: comparison.start()] + comparison[1] + text[comparison.end() :]

    # Ignore an explicitly excluded alternative pack, but never ignore an
    # exclusion of the actual single ten-pack under investigation.
    excluded_target = False

    def exclude(match):
        nonlocal excluded_target
        sizes, multipack = pack_details(match.group())
        if 10 in sizes and not multipack:
            excluded_target = True
        return " "

    text = re.sub(
        r"\b(?:not|avoid|exclude|excluding|without)\s+(?:the\s+)?"
        r"(?:\d+|one|two|ten|twenty|thirty)(?:\s*[×x]\s*\d+)?"
        rf"(?:[ -]+{modifier}){{0,6}}[ -]+(?:pods?|capsules?|packs?|boxes?)\b"
        rf"(?:\s+of\s+(?:\d+|ten|twenty|thirty)(?:(?:\s+{modifier}){{0,6}}\s+(?:pods?|capsules?))?)?",
        exclude,
        text,
    )
    caffeine_conflict = bool(decaf_conflict(text, ""))
    sizes, multipack = pack_details(text)
    return excluded_target or multipack or bool(sizes - {10}) or caffeine_conflict


def eligible(study):
    from .collection import single_original_tenpack
    from .experiments.interventions import dark_requested
    from .retail.offer_terms import decaf_conflict

    brief = study.data.brief
    item = brief.get("item", "").casefold()
    return bool(
        study.merchant
        and single_original_tenpack(brief)
        and not dark_requested(brief)
        and not decaf_conflict(item, "")
        and not any(
            shopper_product_conflict(brief.get(field, "")) for field in ("question", "audience")
        )
    )


def read_page(url):
    if url not in (SHARED, DECAF, REGULAR):
        raise ValueError("Destination outside research scope")
    return uk_scan._read_html(url)


def observation(name, reader):
    url, title, _ = ROUTES[name]
    result = {"title": title, "url": url, "at": datetime.now(UTC).isoformat(), "target": "unknown"}
    try:
        html = reader(url)
    except HTTPError as error:
        error.close()
        return {**result, "answer": f"HTTP {error.code}. Stop public reads. The target is unknown."}
    except (OSError, ValueError, HTTPException):
        return {
            **result,
            "answer": "No readable public page. Stop public reads. The target is unknown.",
        }
    result["digest"] = sha256(html.encode()).hexdigest()
    try:
        page = merchant_pages.inspect("grind" if url == SHARED else "variant", html)
    except (KeyError, ValueError, TypeError, RecursionError, AssertionError):
        page = {}
    if not all(page.get(k) == PLAN["offer"][k] for k in ("sku", "group", "link", "currency")):
        return {
            **result,
            "answer": "The page did not establish a unique UK House Decaf ten-pack offer and selector. Stop and verify identity.",
        }
    result["offer"] = {k: page[k] for k in ("sku", "group", "link", "price", "currency", "stock")}
    target = {"House · PODTRIAL-H": "regular", "House Decaf · PODTRIAL-D": "decaf"}.get(page["buy"])
    if not target:
        return {
            **result,
            "answer": "The offer identifies House Decaf. Its HTML buy target could not be verified.",
        }
    return {
        **result,
        "target": target,
        "answer": f"The offer lists House Decaf · PODTRIAL-D. The HTML buy link points to {page['buy']}.",
    }


OUTCOMES = {
    "contrast": (
        "Test the Decaf link in a browser",
        "The shared page points to regular House. The Decaf selector points to House Decaf. Verify the visible blend in fresh and returning sessions before proposing a change.",
    ),
    "aligned": (
        "Check the visible selection",
        "Both HTML buy links point to House Decaf. The shared link mismatch was not observed. Test what shoppers see before proposing an edit.",
    ),
    "mismatch": (
        "Hold the Decaf link",
        "The Decaf selector itself points to regular House in the HTML. Ask the merchant to investigate the target.",
    ),
    "unstable": (
        "Reconcile conflicting observations",
        "The repeat, control or offer comparison failed. Confirm the current build and offer with the merchant before testing a destination.",
    ),
    "unknown": (
        "Pause for verification",
        "At least one public read did not establish the expected product and buy target. Check access and identity before another run.",
    ),
}


def outcome(evidence):
    if not evidence or ("repeat_shared" in evidence and "shared_page" not in evidence):
        return None
    targets = {k: r["target"] for k, r in evidence.items()}
    if "unknown" in targets.values():
        return "unknown"
    if (
        targets.get("regular_page") == "decaf"
        or ("repeat_shared" in targets and targets.get("shared_page") != targets["repeat_shared"])
        or len({digest(r["offer"]) for r in evidence.values()}) > 1
    ):
        return "unstable"
    if not {"shared_page", "decaf_page"} <= targets.keys():
        return None
    if targets["decaf_page"] == "regular":
        return "mismatch"
    return "aligned" if targets["shared_page"] == "decaf" else "contrast"


class DestinationResearch:
    mode = "research"
    safety_checks = ()  # This fixed product-research mission does not produce campaign handoffs.
    skills = SKILLS
    decisions = frozenset(OUTCOMES)
    handbook = GUIDE

    def __init__(self, plugin, question, *, reader=None):
        if not eligible(plugin.study):
            raise ValueError("Select the UK Grind decaf ten-pack campaign.")
        self.plugin = plugin
        self.question = question
        self.context = {
            "shopper": "UK shopper seeking ten Grind House Decaf pods",
            "sku": "PODTRIAL-D",
        }
        self.snapshot = digest([plugin.study.project, plugin.study.revision, ROUTES, GUIDE])
        self.tools = {
            k: Capability(
                k,
                title + ". " + detail,
                partial(asyncio.to_thread, observation, k, reader or read_page),
                "product_research",
            )
            for k, (_, title, detail) in ROUTES.items()
        }

    def admissible(self, move, seen):
        if not move.remaining:
            return set(move.evidence) == seen.keys()
        order = list(seen) + move.remaining
        return order[0] == "shared_page" and not any(
            r["target"] == "unknown" for r in seen.values()
        )

    def observe(self, name, data):
        return data

    def offline(self, seen):
        def stop(code):
            return {"remaining": [], "decision": code, "evidence": list(seen)}

        def plan(*names):
            return {"remaining": list(names), "decision": "continue", "evidence": []}

        if not seen:
            return plan("shared_page", "decaf_page")
        code = outcome(seen)
        if code in {"unstable", "unknown", "mismatch", "aligned"}:
            return stop(code)
        if "decaf_page" not in seen:
            if seen["shared_page"]["target"] == "regular":
                return plan("decaf_page", "regular_page", "repeat_shared")
            return plan("decaf_page")
        if "regular_page" not in seen:
            return plan("regular_page", "repeat_shared")
        if "repeat_shared" not in seen:
            return plan("repeat_shared")
        return stop(code)

    def conclude(self, code, evidence):
        if outcome(evidence) != code:
            return None
        title, action = OUTCOMES[code]
        return {
            "title": title,
            "answer": action
            + " Static HTML only. No visible selection, purchase or ranking effect was measured.",
            "owner": "Ecommerce lead",
            "decision": code,
        }

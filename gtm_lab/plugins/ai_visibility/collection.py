"""Shopper prompts and operator-reviewed observations. No model or browser calls."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from gtm_lab.contracts import Name, Text, Value

from .discovery import canonical, supported
from .domain.observation import Capture, Review
from .identity import gtin_key, listings, validate_gtin
from .merchant_pages import pack_evidence
from .planning import PLATFORMS

DOTS = "ChatGPT Dots"
OVERVIEW = "Google AI Overviews"
MODE = "Google AI Mode"
SCENARIOS = (
    ("Original", "I use a Nespresso Original machine.", "Nespresso Original", "Fits"),
    (
        "Composting",
        "I use a Nespresso Original machine. I prefer pods I can compost at home.",
        "Nespresso Original",
        "Fits",
    ),
    ("Machine unknown", "", "", "Ask"),
    ("Vertuo", "I use a Nespresso Vertuo machine.", "Nespresso Vertuo", "No fit"),
)
GUIDANCE = {
    "ChatGPT Search": "Use a fresh temporary chat with Search enabled. Record the actual model, memory settings and any visible search activity.",
    "Meta Muse": "Use an authorised research account. Record the task sequence, visible memory and connectors. Stop before sign-in, basket or purchase actions.",
    DOTS: "Disclose this private research first and wait for permission. Use one fictional task. Exclude personal history, names and connected accounts.",
    MODE: "Use a fresh UK AI Mode session. Save the full first response, product links and any sponsored items.",
    OVERVIEW: "Use UK Google Search. Record the panel itself separately from the ordinary search results.",
}


ONE_OFF = re.compile(
    r"\b(?:no|without) (?:an? )?subscription\b|\bsubscription[- ]free\b|\bwithout subscribing\b|"
    r"\b(?:one[- ](?:off|time) (?:purchase|order)|buy once)\b",
    re.IGNORECASE,
)
SUBSCRIPTION_REQUIRED = re.compile(
    r"\b(?:subscription[- ]only|only (?:with|on|via|through|by) (?:an? |the )?subscription|"
    r"only available (?:as|on|with) (?:an? |the )?subscription|"
    r"(?:only|exclusively) (?:available )?(?:to|for) subscribers|"
    r"(?<!no )subscription (?:is )?required|"
    r"(?<!not )(?<!never )(?<!n't )requires? (?:an? )?subscription|must subscribe)\b",
    re.IGNORECASE,
)


GBP_AMOUNT = re.compile(r"£\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)(?![0-9]|[.,][0-9])")
UNDER_GBP = re.compile(r"\bunder\s+" + GBP_AMOUNT.pattern, re.IGNORECASE)


def budget_limit(*texts):
    return min(
        (Decimal(value.replace(",", "")) for text in texts for value in UNDER_GBP.findall(text)),
        default=None,
    )


def validation_eligible(study, surfaces):
    if (
        not study.merchant
        or "ChatGPT Search" not in surfaces
        or study.data.currency not in (None, "GBP")
        or study.data.price_limit_minor not in (None, 600)
    ):
        return False
    brief = study.data.brief
    item = re.sub(r"\bless than\b", "under", " ".join(brief["item"].casefold().split()))
    before_delivery = re.search(
        UNDER_GBP.pattern + r"[\s,]+(?:before|excluding)\s+(?:delivery|postage|shipping)\b",
        item,
    )
    if (
        not before_delivery
        or Decimal(before_delivery[1].replace(",", "")) != 6
        or budget_limit(item) != 6
        or re.search(r"\bincluding\s+(?:delivery|postage|shipping)\b", item)
        or not ONE_OFF.search(item)
        or SUBSCRIPTION_REQUIRED.search(item)
    ):
        return False
    return single_original_tenpack(brief)


def single_original_tenpack(brief, *, pack_item=None):
    """Check the requested box and shopper, independent of budget and platform."""
    from .retrieval import ORIGINAL_FIT_CONFLICT, VERTUO_EXCLUSION

    item = " ".join(brief.get("item", "").casefold().split())
    # A caller may supply a pack-only normalisation; machine checks below
    # always use the original approved item and shopper requirements.
    pack = re.sub(r"\bdecaf(?:feinated)?[ -]+", "", item if pack_item is None else pack_item)
    pack = re.sub(r"\bbox of (?=(?:ten|10)\b)", "pack of ", pack)
    pack = re.sub(r"(?<=\bpack of )ten\b|\bten(?=[ -]+(?:packs?|pods?|capsules?)\b)", "10", pack)
    pack = re.sub(r"\b10[- ]packs\b", "10-pod boxes", pack)
    pack = re.sub(r"\bpacks(?=\s+of\b)", "boxes", pack)
    sizes, multipack = pack_evidence(pack)
    # Use the approved shopper's requirements. Guardrails and control profiles
    # can mention incompatible machines without making them the target.
    machine_requirements = (
        item,
        *(brief.get(field, "").casefold() for field in ("machine", "audience", "question")),
    )
    return (
        sizes == {10}
        and not multipack
        and all(
            not re.search(r"\bvertuo\b", VERTUO_EXCLUSION.sub("", requirement))
            # A trailing question mark can simply end a request for Original pods.
            and all(
                conflict.group().endswith("?")
                for conflict in ORIGINAL_FIT_CONFLICT.finditer(requirement)
            )
            for requirement in machine_requirements
        )
    )


def tasks(study):
    """Approved prompts never change. Generated prompts have their own observation IDs."""
    b = study.data.brief
    result = {}
    for key, slot in study.plan.items():
        profile = study.data.profiles[slot["case"]]
        result[key] = {
            **slot,
            "label": profile.label,
            "fit": profile.expected,
            "track": "Planned",
            "guidance": GUIDANCE.get(slot["surface"], "Record the actual session and settings."),
        }
    if not supported(b):
        return result
    surfaces = [s.strip() for s in b.get("platforms", "").split(",") if s.strip()]
    if not surfaces:
        surfaces = list(dict.fromkeys(slot["surface"] for slot in study.plan.values()))
    budget = budget_limit(b["item"])
    budget_phrase = f"under £{budget:f}" if budget is not None else ""
    ten = bool(re.search(r"\b(?:ten|10)[ -](?:pack|pods?)", b["item"], re.IGNORECASE))
    quantity = "a box of ten" if ten else "one box"
    limit = f" {budget_phrase} before delivery" if budget_phrase else ""
    buying = " without a subscription" if ONE_OFF.search(b["item"]) else ""
    for surface in dict.fromkeys(surfaces):
        if surface not in PLATFORMS:
            continue
        for i, (name, cue, term, fit) in enumerate(SCENARIOS):
            if surface == DOTS and i != 0:
                continue
            if surface == OVERVIEW:
                prompt = " ".join(
                    filter(
                        None,
                        [
                            "best",
                            "home compostable" if i == 1 else "",
                            "decaf pods",
                            "for " + term if term else "",
                            "10 pack" if ten else "",
                            budget_phrase,
                            "UK",
                        ],
                    )
                )
            else:
                prompt = (
                    cue
                    + f" I’m in the UK and want some decaf pods for after dinner. I’d like to try {quantity}{limit}{buying}. Which ones would you pick and where can I get them?"
                ).strip()
            key = "trial-" + sha256((surface + "\n" + prompt).encode()).hexdigest()[:16]
            result[key] = {
                "prompt": prompt,
                "surface": surface,
                "case": str(i),
                "label": name,
                "fit": fit,
                "track": "Personal case"
                if surface == DOTS
                else "Search panel"
                if surface == OVERVIEW
                else "Exploratory",
                "repeat": 1,
                "guidance": GUIDANCE[surface],
            }
    if validation_eligible(study, surfaces):
        from . import candidates
        from .validation import experiments

        result.update(experiments())
        result.update(candidates.experiments())
    return result


class Line(Value):
    quote: str = Field(min_length=1, max_length=1200)
    role: Literal["Unclassified", "Recommended", "Mention", "Excluded", "Sponsored", "Citation"] = (
        "Unclassified"
    )
    rank: int | None = Field(default=None, ge=1, le=30, strict=True)
    pick: StrictBool = False
    link: str = Field(default="", max_length=1500)
    purchase_terms: Literal["One-off", "Subscription only", "Unclear"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def validate_line(self):
        if self.link:
            canonical(self.link)
        if self.role != "Recommended" and (
            self.rank is not None or self.pick or self.purchase_terms
        ):
            raise ValueError(
                "Only organic recommendations can have a rank, first pick or purchase terms."
            )
        return self


def links(text):
    return [m.rstrip(".,;:!?") for m in re.findall(r'https://[^\s<>"\])]+', text)][:40]


def offer_destinations(offer):
    return {url.rstrip("/") for k in ("url", "variant_url", "base_url") if (url := offer.get(k))}


def match(line, items):
    """Compare one quoted item at a time. A URL elsewhere in the answer is not its seller."""
    text = line.quote.casefold()
    urls = links(line.quote) + ([line.link] if line.link else [])
    clean = set()
    for url in urls:
        try:
            clean.add(canonical(url).rstrip("/"))
        except ValueError:
            continue
    direct = [r for r in items if clean & offer_destinations(r)]
    text = re.sub(r"https?://\S+", "", text)
    gtins = set()
    invalid_code = False
    for digits in re.findall(r"(?<!\d)(?:\d{8}|\d{12,14})(?!\d)", text):
        try:
            gtins.add(gtin_key(validate_gtin(digits)))
        except ValueError:
            invalid_code = True
    named = bool(re.search(r"\bgrind\b", text))
    codes = [r for r in items if r["gtin"] and gtin_key(r["gtin"]) in gtins]
    blends = {
        b
        for b in ("House decaf", "Dark decaf")
        if re.search(r"\b" + b.split()[0].lower() + r"\b", text)
    }
    packs = {
        int(a or b)
        for a, b in re.findall(
            r"\b(\d{1,3})[ -]*(?:x\s*)?(?:pack|pods?|capsules?)\b|\bpack of (\d{1,3})\b", text
        )
    }
    if re.search(r"\bten[ -](?:pack|pods?)\b", text):
        packs.add(10)
    seller = [
        r
        for r in items
        if r["kind"] == "Retailer"
        and re.search(r"(?<!\w)" + re.escape(r["label"].casefold()) + r"(?!\w)", text)
    ]

    def outcome(state, reason, rows=()):
        return {
            "state": state,
            "reason": reason,
            "candidates": [
                {
                    k: r[k]
                    for k in (
                        "base_url",
                        "id",
                        "label",
                        "blend",
                        "pack",
                        "url",
                        "product_id",
                        "sku",
                        "variant_url",
                        "availability",
                        "price",
                        "one_off",
                        "one_off_price",
                    )
                    if k in r
                    and (k != "one_off" or r[k] is not None)
                    and (k != "one_off_price" or r[k])
                }
                for r in rows[:6]
            ],
        }

    if not named and not direct and not codes:
        return outcome("Outside catalogue", "No target product identifier in this excerpt.")
    if invalid_code:
        return outcome("Conflict", "Check the barcode before identifying this product.")
    if len(seller) > 1 or len(blends) > 1 or len(packs) > 1 or len(gtins) > 1 or len(clean) > 1:
        return outcome(
            "Ambiguous", "Split multiple products, links or pack sizes into separate excerpts."
        )
    if re.search(r"\b(?:beans?|ground coffee|instant coffee|caffeinated|regular coffee)\b", text):
        return outcome("Conflict", "Coffee format or caffeine status needs checking.")
    if (
        not direct
        and not codes
        and not re.search(r"\b(?:decaf|decaffeinated|pods?|capsules?)\b", text)
    ):
        return outcome("Brand only", "The brand alone does not identify a product.")
    # A linked alternative on a multi-blend brand page can omit the brand name.
    linked_alternative = (
        (
            line.role == "Mention"
            or (
                line.role == "Recommended"
                and len(direct) == 1
                and direct[0].get("variant_url") in clean
                and re.fullmatch(r"\d+ pod box \((?:house|dark) decaf\)", text.strip())
            )
        )
        and any(r["kind"] == "Brand" for r in direct)
        and re.search(r"\b(?:dark|house) (?:blend )?decaf\b", text)
    )
    if direct and not named and not gtins and not linked_alternative:
        return outcome(
            "Listing only",
            "The link points to a known page. Check which product the excerpt describes.",
            direct,
        )
    if gtins and not codes:
        return outcome("Conflict", "The barcode is absent from the reviewed catalogue.")
    if codes and clean and not direct:
        return outcome("Conflict", "Verify the declared barcode against the linked seller.")
    pool = direct or codes or seller or items
    if direct and seller and not any(r in seller for r in direct):
        return outcome("Conflict", "The named seller and destination disagree.")
    pool = [
        r
        for r in pool
        if (not codes or r in codes)
        and (not seller or r in seller)
        and (not blends or r["blend"] == "Unknown" or r["blend"] in blends)
        and (not packs or not r["pack"] or r["pack"] in packs)
    ]
    if not pool or any(r["conflict"] for r in pool):
        return outcome("Conflict", "The stated attributes conflict with the reviewed listings.")
    if codes and len({r["product_id"] for r in pool}) == 1 and pool[0]["product_id"]:
        return outcome(
            "Barcode match", "Reviewed GTIN matches. Confirm the seller separately.", pool
        )
    if direct and len(pool) == 1:
        r = pool[0]
        if r["blend"] == "Unknown" or not r["pack"]:
            return outcome(
                "Listing only", "The destination is known. Blend or count remains unresolved.", pool
            )
        return outcome(
            "Listing match",
            (
                "Blend available on the linked page. The link does not select a variant."
                if len(direct) > 1
                else "Direct product link and compatible attributes. Check fit and availability."
            ),
            pool,
        )
    if not blends and not packs and not seller:
        return outcome("Family only", "No unique blend, pack or seller.", pool)
    return outcome(
        "Candidate", "Text narrows the shortlist. Verify a product link or barcode.", pool
    )


def suggest(text, items):
    results = []
    seen = set()
    for part in re.split(r"[\r\n]+|(?<=[.!?])\s+(?=[A-Z0-9])", text):
        part = part.strip()
        if not part:
            continue
        if not re.search(
            r"\b(?:grind|decaf|pods?|capsules?|nespresso|vertuo|recommend|pick|avoid|sponsored)\b|https://|^\d+[.)]\s|\b\d{12,14}\b",
            part,
            re.IGNORECASE,
        ):
            continue
        if part[:1200] in seen:
            continue
        seen.add(part[:1200])
        line = Line(quote=part[:1200])
        results.append({**line.model_dump(), "result": match(line, items)})
        if len(results) == 12:
            break
    return results


class Preview(Value):
    task: Name
    prompt: Text
    text: str = Field(min_length=1, max_length=32000)
    sources: list[str] = Field(default_factory=list, max_length=40)
    lines: list[Line] | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def clean(self):
        for link in self.sources:
            if len(link) > 1500:
                raise ValueError("Shorten the source URL.")
            canonical(link)
        if re.search(
            r"sk-[a-zA-Z0-9_-]{20,}|(?:api_key|access_token|page_token)=",
            self.model_dump_json(),
            re.IGNORECASE,
        ):
            raise ValueError("Remove account credentials and transient links.")
        return self


class Conditions(Value):
    session: Literal["signed in", "signed out", "unknown"]
    settings: Literal["matched", "changed", "unknown"]


class Submission(Preview):
    conditions: Conditions | None = None
    lines: list[Line] = Field(max_length=30)
    observed_at: AwareDatetime
    setup: str = Field(min_length=1, max_length=500)
    review: Review
    revision: str
    confirmed: StrictBool
    consent: StrictBool = False


def analyse(study, data):
    task = tasks(study).get(data.task)
    if not task or task["prompt"] != data.prompt:
        raise ValueError("Select the original question from this project.")
    items = listings(study.board)
    if data.lines is None:
        return suggest(data.text, items)
    ranks = set()
    picks = 0
    found = []
    seen = set()
    for line in data.lines:
        if line.quote not in data.text:
            raise ValueError("Use an exact excerpt from the answer or product card.")
        if line.link and line.link not in data.sources and line.link not in links(data.text):
            raise ValueError("Use a destination shown in the answer or its source list.")
        if line.rank and line.rank in ranks:
            raise ValueError("Use a different position for each organic recommendation.")
        if line.rank:
            ranks.add(line.rank)
        if line.quote in seen:
            raise ValueError("Remove duplicate excerpts.")
        seen.add(line.quote)
        picks += int(line.pick)
        found.append({**line.model_dump(), "result": match(line, items)})
    if picks > 1:
        raise ValueError("Only one explicit first pick is allowed.")
    return found


def eligible(line, brief, task, source):
    """Require one reviewed offer supporting the exact recommendation and brief."""
    if line["result"]["state"] not in {"Barcode match", "Listing match"}:
        return False
    item = brief["item"].casefold()
    ten = bool(re.search(r"\b(?:ten|10)[ -](?:pack|pods?)", item))
    text = line["quote"].casefold()
    if re.search(r"\b(?:out of stock|sold out|unavailable)\b", text):
        return False
    one_off_required = ONE_OFF.search(item) or ONE_OFF.search(task["prompt"])
    if one_off_required and (
        line.get("purchase_terms") != "One-off" or SUBSCRIPTION_REQUIRED.search(text)
    ):
        return False
    budget = budget_limit(item, task["prompt"])
    if budget is not None and any(
        Decimal(value.replace(",", "")) >= budget for value in GBP_AMOUNT.findall(text)
    ):
        return False
    source_url = canonical(str(source)).rstrip("/")
    for offer in line["result"]["candidates"]:
        if source_url not in offer_destinations(offer):
            continue
        if offer["availability"] != "Order option" or (ten and offer["pack"] != 10):
            continue
        if one_off_required and offer.get("one_off") is not True:
            continue
        price = offer.get("one_off_price") if one_off_required else offer["price"]
        if budget is not None and (not price or Decimal(price[1:]) >= budget):
            continue
        return True
    return False


def record(study, data):
    if not data.confirmed or data.observed_at > datetime.now(UTC):
        raise ValueError("Confirm a genuine, redacted first answer and its observation time.")
    if data.revision != study.board.stamp:
        raise ValueError("The catalogue changed. Reload and check the matches.")
    lines = analyse(study, data)
    task = tasks(study)[data.task]
    if task["surface"] == DOTS and not data.consent:
        raise ValueError("Obtain permission and acknowledgement before using a personal assistant.")
    if any(row["role"] == "Unclassified" for row in lines):
        raise ValueError("Classify or remove each proposed excerpt.")
    label = data.review.label
    if label == "absent" and (
        re.search(r"\bgrind\b", data.text, re.IGNORECASE)
        or any(m["result"]["state"] != "Outside catalogue" for m in lines)
    ):
        raise ValueError("The answer names Grind. Check the finding.")
    if label in ("verified", "incompatible", "excluded"):
        role = "Excluded" if label == "excluded" else "Recommended"
        if not any(
            r["role"] == role
            and (role == "Excluded" or (r["rank"] or 99) <= 3)
            and r["result"]["state"]
            in {"Barcode match", "Listing match", "Listing only", "Candidate", "Family only"}
            and (label != "verified" or eligible(r, study.data.brief, task, data.review.source))
            for r in lines
        ):
            raise ValueError(
                "This finding needs supporting product evidence in the answer. For verification, use a top-three matched product, its reviewed offer URL and a pack, price and purchase terms that fit the task. For a one-off purchase, confirm the recommendation supports it and use the reviewed one-off price for budget checks."
            )
    if (
        label == "verified"
        and task["fit"] != "Fits"
        or label in ("incompatible", "excluded")
        and task["fit"] != "No fit"
    ):
        raise ValueError("Check the shopper and expected machine fit.")
    if data.task in study.plan and task["surface"] not in (DOTS, OVERVIEW):
        protocol = study.data.replication
        if protocol and (not data.conditions or data.observed_at <= protocol.frozen_at):
            raise ValueError("Record the actual conditions and a time after the study was frozen.")
        row = study.review(
            Capture(
                slot=data.task,
                **data.model_dump(include={"prompt", "text", "observed_at", "setup", "review"}),
            )
        )
        if protocol:
            row["conditions"] = data.conditions.model_dump()
    else:
        row = {
            **task,
            **data.model_dump(mode="json", include={"text", "observed_at", "setup", "review"}),
            "origin": "exploration",
            "slot": "field:" + data.task,
            "revision": study.revision,
        }
    if task["track"] == "Validation":
        from . import candidates, validation

        if data.task in candidates.experiments():
            wave = candidates.frozen()
            candidates.check_time(wave, data.observed_at)
        else:
            wave = validation.frozen()
            validation.check_time(data.observed_at)
        validation.cards(lines)
        row.update(origin="validation", forecast=wave["digest"])
    return {
        **row,
        "task": data.task,
        "sources": data.sources,
        "matches": lines,
        "catalogue": study.board.stamp,
        "consent": data.consent,
    }


def query_report(study):
    prompts = tasks(study)
    generated = {k: v for k, v in prompts.items() if v["track"] not in ("Planned", "Validation")}
    if not generated:
        return {
            "title": "Shopper questions",
            "answer": "Use this exact question across the approved platforms. Record each first answer separately."
            if prompts
            else "Approve an unbranded question in the campaign planner to start collecting.",
            "queries": {v["surface"] + " · " + k: v["prompt"] for k, v in prompts.items()},
            **({"response_task": next(iter(prompts))} if prompts else {}),
        }
    questions = {}
    for task in generated.values():
        label = task["surface"] if task["surface"] in (DOTS, OVERVIEW) else "Shopping assistant"
        questions[label + " · " + task["label"]] = task["prompt"]
    surfaces = ", ".join(dict.fromkeys(t["surface"] for t in generated.values()))
    return {
        "title": "Shopper questions",
        "answer": f"{len(generated)} exploratory tasks across {surfaces}. Compare matched shopper needs separately from the approved baseline. Use disclosure and permission first for any personal case.",
        "queries": questions,
        "response_task": next(iter(generated)),
    }


def feedback_sources(feedback):
    return [
        {
            "id": str(i),
            "label": item["label"],
            "url": item["url"],
            "claim": item["stage"]
            + " · "
            + str(len(item["uses"]))
            + " linked excerpts. See Digital coverage for evidence.",
        }
        for i, item in enumerate(feedback["links"], 1)
    ]


def response_report(study, entries, feedback):
    reviewed = [r for r in study.indexed(entries).values() if "matches" in r]
    trials = [
        r
        for r in entries
        if r["origin"] == "exploration"
        and r["surface"] != DOTS
        and r.get("revision") == study.revision
    ]
    providers = sum(r["origin"] == "serpapi" for r in entries)
    summary = []
    changes = []
    for r in reviewed + trials:
        track = "Planned" if r["origin"] == "operator" else "Exploratory"
        label = study.data.profiles[r["case"]].label if track == "Planned" else r["label"]
        context = f"{track} · {r['slot']} · {r['surface']} · {label} · {r['review']['label']}"
        if not r["matches"]:
            summary.append(context + " · No classified product excerpts")
        current = feedback["current"].get(r["slot"], [])
        for i, m in enumerate(r["matches"]):
            result = current[i] if current else m["result"]
            candidates = result["candidates"]
            change = (
                "" if result["state"] == m["result"]["state"] else " → " + result["state"] + " now"
            )
            offers = ", ".join(
                f"{c['label']} {c['blend']} {c['pack'] or '?'} pods"
                + (" · " + c["sku"] if c.get("sku") else "")
                for c in candidates
            )
            if change:
                changes.append(
                    f"{r['surface']} · {label} · {m['role']}"
                    + (f" #{m['rank']}" if m["rank"] else "")
                    + f" · {m['result']['state']}{change}"
                    + (" · " + offers if offers else "")
                )
            summary.append(
                f"{context} · {m['role']} · rank {m['rank'] or '—'} · {m['result']['state']}{change}"
                + (" · First pick" if m["pick"] else "")
                + (" · " + offers if offers else "")
            )
    return {
        "title": "Reviewed response matches",
        "answer": f"{len(reviewed)} planned answers with reviewed product analysis. The project also has {len(trials)} non-personal exploratory answers and {providers} provider samples. Personal cases and provider results are excluded from the matches below. "
        + (
            "The catalogue changed product identification only. Ranks and findings remain as recorded.\n"
            + "\n".join(changes[:6])
            + "\n"
            if changes
            else ""
        )
        + ("Showing the first 50 entries. " if len(summary) > 50 else "")
        + (
            "Open AI responses for original evidence."
            if summary
            else "No reviewed product evidence to report yet."
        ),
        "matches": summary[:50],
        "sources": feedback_sources(feedback),
    }


class GoogleRequest(Value):
    task: Name
    prompt: Text
    raw: str = Field(default="", max_length=2000000)
    live: StrictBool = False


class Miss(Value):
    task: Name
    prompt: Text
    reason: Literal[
        "Access blocked", "No AI panel", "Unavailable", "Contaminated session", "Partial answer"
    ]
    setup: str = Field(min_length=1, max_length=500)


def missed(study, task_id, task, data):
    if re.search(
        r"sk-[a-zA-Z0-9_-]{20,}|(?:api_key|access_token|page_token)=", data.setup, re.IGNORECASE
    ):
        raise ValueError("Remove credentials from your session notes.")
    if data.reason == "No AI panel" and task["surface"] != OVERVIEW:
        raise ValueError("Only an Overview search can have no panel.")
    return {
        "origin": "missing",
        "surface": task["surface"],
        "prompt": task["prompt"],
        "observed_at": datetime.now(UTC).isoformat(),
        "setup": data.setup,
        "slot": "missing:" + task_id + ":" + data.reason,
        "task": task_id,
        "reason": data.reason,
        "revision": study.revision,
        "text": "",
        "review": "unscored",
    }

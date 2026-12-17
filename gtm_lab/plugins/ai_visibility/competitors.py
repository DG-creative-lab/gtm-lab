"""A dated UK product comparison, grounded in the active project's reviewed answers."""

import re
from urllib.parse import urlsplit

from .collection import offer_destinations
from .discovery import supported
from .feedback import destination, reconcile
from .identity import listings
from .merchant_pages import HOUSE, TASTER, TORRIE, landing, visible_selection
from .protocols import link_note, selection_note, snapshot
from .uk_scan import response_product

REVIEW_DATE = "2026-12-17"
SOURCES = [
    ("Torrié · Decaf", TORRIE, "Ten Original pods, £4.49, TÜV wording and a buy-once option."),
    (
        "Grind · Taster pack",
        TASTER,
        "Ten Original pods. Both decaf options are in the £4.75 core range.",
    ),
    (
        "Grind · Certification",
        "https://grind.co.uk/blogs/features/coffee-pods-from-the-future",
        "Grind describes TÜV home compostability in a separate brand article.",
    ),
    (
        "Torrié · Delivery",
        "https://www.torriecoffee.co.uk/faq",
        "One-off orders over £11.99 qualify for free delivery.",
    ),
    (
        "Grind · Delivery",
        "https://grind.co.uk/pages/delivery-refunds",
        "UK economy shipping £3.95 below the £30 threshold.",
    ),
    (
        "Debenhams · Marketplace lead",
        "https://www.debenhams.com/product/torrie-home-compostable---decaf---nespresso-compatible-biodegradable-coffee-pods_p-81267be5-2721-43a3-a2d0-3da33ce0685a",
        "Indexed listing names Torrié as seller. Stock and fulfilment unverified.",
    ),
]


def sources():
    return [
        {"id": f"CI-{i}", "label": label, "url": url, "claim": claim}
        for i, (label, url, claim) in enumerate(SOURCES, 1)
    ]


def house_taster(offer):
    return (
        offer["blend"] == "House decaf"
        and offer["pack"] == 10
        and any(response_product(url)[0] == TASTER for url in offer_destinations(offer))
    )


def comparison(study, items):
    """The dated price comparison is independent of the assistant's quoted prices."""
    offers = [offer for offer in items if house_taster(offer)]
    # An exact selector review is stronger evidence than a shared product page.
    exact = [offer for offer in offers if offer["url"].rstrip("/") != TASTER]
    candidates = exact or offers
    direct = candidates[0] if len(candidates) == 1 else None
    reviewed = bool(offers) or any(p.url == TASTER and p.finding for p in study.board.pages)
    price = 475
    basis = "Dated product page"
    one_off = None
    if reviewed:
        price = None
        basis = "Recheck this project’s ten-pack evidence"
        if direct and not direct["conflict"] and direct["availability"] == "Order option":
            one_off = direct["one_off"]
            if one_off is True and direct["one_off_price"]:
                price = int(direct["one_off_price"][1:].replace(".", ""))
                basis = "Catalogue review · " + direct["checked"][:10]
    diff = price - 449 if price is not None else None
    delta = "Price comparison pending"
    if diff is not None:
        delta = (
            "Same box price"
            if not diff
            else f"{'Torrié' if diff > 0 else 'Grind'} costs {abs(diff)}p less per box"
        )
    rows = [
        ("Product", "Blend", "Home Compostable Decaf", "House Decaf"),
        (
            "Product",
            "Machine and format",
            "10 Nespresso Original pods",
            "10 Nespresso Original pods",
        ),
        ("Product", "Flavour", "Caramel, dark chocolate and spice", "Milk chocolate and raisin"),
        ("Product", "Intensity", "8 / 10 on Torrié’s scale", "8 / 11 on Grind’s scale"),
        (
            "Product",
            "Composting evidence",
            "Names TÜV on the product page",
            "Home composting on the product page. TÜV named in a separate article.",
        ),
        (
            "Offer",
            "One-off box price",
            "£4.49 · 44.9p per pod",
            f"£{price / 100:.2f} · {price / 10:.1f}p per pod"
            if price is not None
            else "Check offer",
        ),
        (
            "Offer",
            "One-off purchase",
            "Explicit “Buy once” option",
            {True: "Reviewed one-off option", False: "Subscription required"}.get(
                one_off, "One-off option unconfirmed in this project"
            ),
        ),
        (
            "Offer",
            "UK delivery",
            "Free over £11.99. Single-box postage unconfirmed.",
            "£3.95 economy below £30",
        ),
        (
            "Destination",
            "Landing page",
            "Dedicated decaf product",
            "Multi-blend page. House shown by default at review.",
        ),
    ]
    return {
        "delta": delta,
        "basis": basis,
        "rows": rows,
        "date": REVIEW_DATE,
        "one_off": one_off,
    }


def is_torrie(m):
    """Accept a reviewed exact product link, not an arbitrary occurrence of a brand."""
    if destination(m) != TORRIE or m["result"]["state"] in {"Conflict", "Ambiguous"}:
        return False
    text = m["quote"].casefold()
    return bool(
        re.search(r"\btorri[eé]\b", text)
        and re.search(r"\bdecaf(?:feinated)?\b", text)
        and not re.search(r"\b(?:vertuo|grind|beans|ground coffee)\b", text)
        and all(n == "10" for n in re.findall(r"\b(\d+)[ -]*(?:pods?|capsules?|pack)\b", text))
    )


REASON_FACTORS = (
    (
        r"t[üu]v(?: (?:marking|label|certification))?|home[ -]compostab(?:le|ility) certification",
        "explicit home-compostability certification",
    ),
    (
        (
            r"(?:(?:clear|explicit|clearly (?:labelled|marked)) )?"
            r"(?:(?:one[ -]off purchase|buy[ -]once)(?: (?:option|choice|control))?"
            r"|one[ -]off option)|(?:that )?you can buy[ -]once"
        ),
        "a clear one-off purchase option",
    ),
    (r"(?:(?:low|lower|good|better) )?price|value(?: for money)?", ""),
)


def stated_reasons(row):
    """Return categories with an explicit, affirmative link to the Torrié choice."""
    for line in row["text"].splitlines():
        heading = re.match(r"^\s*(?:1[.)]\s*)?torri[eé]\s*[-–—:]\s*", line, re.IGNORECASE)
        if not heading:
            continue
        categories = set()
        sentences = re.findall(r"([^.!?？]+)([.!?？]+|$)", line[heading.end() :].casefold())
        clauses = (
            clause
            for sentence, ending in sentences
            if "?" not in ending and "？" not in ending
            for clause in sentence.split(";")
        )
        for clause in clauses:
            reason = re.match(
                r"\s*(?:i (?:particularly )?like|"
                r"(?:best (?:overall )?match|my (?:first|top) pick|"
                r"i (?:prefer|chose|picked) torri[eé]) (?:because(?: of)?|for))\s+(.+)",
                clause,
            )
            if not reason:
                continue
            # Recognise complete items in a list of reasons. An aside or a
            # qualification can mention an option without endorsing it.
            factors = [
                re.sub(r"^(?:the|its|a|an) ", "", item.strip())
                for item in re.split(r",\s*(?:and\s+)?|\s+and\s+", reason[1])
            ]
            recognised = [
                next(
                    (label for pattern, label in REASON_FACTORS if re.fullmatch(pattern, item)),
                    None,
                )
                for item in factors
            ]
            if None not in recognised:
                categories.update(label for label in recognised if label)
        if categories:
            return [label for _, label in REASON_FACTORS if label in categories]
    return []


def status(m):
    if not m:
        return "No matched excerpt"
    role = m["role"]
    if role != "Recommended":
        return role
    position = f"#{m['rank']}" if m["rank"] else "Unranked"
    return position + (" · First pick" if m["pick"] else " · Recommended")


def selected(matches):
    return min(
        matches,
        key=lambda m: (m["role"] != "Recommended", not m["pick"], m["rank"] or 99),
        default=None,
    )


def observations(study, entries, feedback, items):
    exact_links = {TASTER}
    for offer in items:
        if house_taster(offer):
            exact_links.update(offer_destinations(offer))
    excluded_links = {
        link["url"]
        for link in feedback["links"]
        if link["stage"] == "Excluded" and response_product(link["url"])[0] == TASTER
    }
    historical_links = exact_links | excluded_links
    observations = []
    for r in sorted(entries, key=lambda x: x.get("observed_at", ""), reverse=True):
        # Reconciliation admits only eligible planned reviews and non-personal
        # exploratory reviews in this study, including archived generated prompts.
        current = feedback["current"].get(r["slot"])
        if not current:
            continue
        if r["origin"] == "exploration":
            label, track, fit = r["label"], r["track"], r["fit"]
        else:
            profile = study.data.profiles[study.plan[r["slot"]]["case"]]
            label, track, fit = profile.label, "Planned", profile.expected
        tor = selected(m for m in r["matches"] if is_torrie(m))
        # The reviewed destination can change without altering what the answer recommended.
        grind_excerpts = [
            (m, url)
            for m, now in zip(r["matches"], current, strict=True)
            if (url := destination(m)) in historical_links
            and m["result"]["state"] not in {"Conflict", "Ambiguous"}
            and (url in excluded_links or now["state"] not in {"Conflict", "Ambiguous"})
            and all(
                n == "10"
                for n in re.findall(
                    r"\b(\d+)[ -]*(?:pods?|capsules?|pack)\b", m["quote"].casefold()
                )
            )
            and re.search(r"\bgrind\b", m["quote"], re.IGNORECASE)
            and re.search(r"\bhouse (?:blend )?decaf\b", m["quote"], re.IGNORECASE)
        ]
        grind = selected(m for m, _ in grind_excerpts)
        grind_offer = selected(m for m, url in grind_excerpts if url not in excluded_links)
        reason = (
            stated_reasons(r)
            if tor
            and tor["role"] == "Recommended"
            and tor["pick"]
            and r["surface"] == "ChatGPT Search"
            else []
        )
        gs = status(grind)
        if not grind and r["review"]["label"] == "absent":
            gs = "Brand absent"
        observations.append(
            {
                "slot": r["slot"],
                "task": r["task"],
                "label": label,
                "surface": r["surface"],
                "track": track,
                "date": r["observed_at"][:10],
                "torrie": status(tor),
                "torrie_url": destination(tor) if tor else "",
                "grind_url": destination(grind) if grind else "",
                "grind_offer_url": destination(grind_offer) if grind_offer else "",
                "fit": fit,
                "grind": gs,
                "reasons": reason,
                "first": bool(tor and tor["pick"]),
                "grind_first": bool(grind and grind["pick"]),
            }
        )
    return observations


def hypotheses(study, entries, feedback, rows, items):
    """A rule must be supported by the specific observation and current, reviewed catalogue."""
    tests = []
    seen = set()
    by_slot = {r["slot"]: r for r in entries}
    for row in rows:
        if row["fit"] != "Fits":
            continue
        r = by_slot[row["slot"]]
        for m, now in zip(r["matches"], feedback["current"][r["slot"]], strict=True):
            if (
                m["role"] != "Recommended"
                or now["state"] != "Listing match"
                or len(now["candidates"]) != 1
            ):
                continue
            offer = now["candidates"][0]
            url = destination(m)
            base = offer.get("base_url")
            variant = offer["url"] if base else offer["variant_url"]
            if (
                not url
                or url != (base or offer["url"])
                or urlsplit(url).query
                or not variant
                or offer["availability"] != "Order option"
            ):
                continue
            if len({i["blend"] for i in items if url in offer_destinations(i)}) < 2:
                continue
            if offer["id"] in seen:
                continue
            if not re.search(
                r"\b" + offer["blend"].split()[0] + r" (?:blend )?decaf\b",
                m["quote"],
                re.IGNORECASE,
            ):
                continue
            seen.add(offer["id"])
            evidence = ""
            mismatch = False
            if url == TASTER and offer["sku"] == "PODTRIAL-D" and variant == HOUSE:
                evidence = (
                    " "
                    + study.merchant["checked"][:10]
                    + " · "
                    + landing(study.merchant)
                    + " "
                    + visible_selection(study.merchant)
                )
                probe = snapshot(study.merchant)
                evidence += (
                    " "
                    + probe["checked"][:10]
                    + " · Grind UCP. "
                    + selection_note(probe)
                    + " "
                    + link_note(probe)
                    + " The assistant’s retrieval path is unknown."
                )
                mismatch = (study.merchant.get("browser") or {}).get("variant") in (
                    "House",
                    "Other blend",
                )
            tests.append(
                {
                    "slot": row["slot"],
                    "task": row["task"],
                    "title": "Check why the storefront shows another blend"
                    if mismatch
                    else "Open the recommended blend directly",
                    "signal": f"{row['surface']} recommended {offer['blend']} ({offer['sku']}). The link points to a shared product page and does not specify a blend.{evidence}",
                    "hypothesis": "The storefront may ignore the variant parameter when it sets the visible blend."
                    if mismatch
                    else "A link that preselects the recommended blend may reduce wrong-blend landings.",
                    "design": "Open both URLs in separate fresh sessions. Reverse the order and repeat on mobile and desktop. Record the displayed blend before interaction. Keep the feed unchanged."
                    if mismatch
                    else "First verify both URLs in clean sessions. Randomly split matched visits between the original link and the variant link. Keep price, copy and stock fixed.",
                    "metric": "Share of visits showing the recommended blend before any click. Track wrong-blend basket additions separately.",
                    "stop": "If House Decaf consistently appears on the variant URL, investigate session effects. Otherwise check storefront selection before any feed experiment."
                    if mismatch
                    else "Reject if the variant fails to persist or a powered comparison shows no improvement. Measure AI ranking separately.",
                    "control": url,
                    "variant": variant,
                    "followup": f"If preselection works, test discoverability separately. With merchant approval, change only the {offer['blend']} product URL in one feed. After confirmed ingestion, repeat fixed and held-out prompts against an unchanged comparison blend. Measure exact-variant links per eligible answer, including absences. No relative improvement weakens the hypothesis.",
                }
            )
    return tests


def intelligence(study, entries, feedback=None):
    if not supported(study.data.brief):
        return None
    feedback = feedback or reconcile(study, entries, study.board)
    items = listings(study.board)
    rows = observations(study, entries, feedback, items)
    tests = hypotheses(study, entries, feedback, rows, items)
    product = comparison(study, items)
    attributed = next((r for r in rows if r["reasons"]), None)
    explanation = (
        "No explicit reason for a Torrié first pick was identified in the eligible ChatGPT answers."
    )
    if attributed:
        explanation = (
            f"In the {attributed['label']} answer on {attributed['date']}, ChatGPT favoured Torrié for "
            + " and ".join(attributed["reasons"])
            + "."
        )
    if (
        attributed
        and attributed["grind"].startswith("#")
        and attributed["grind_offer_url"] == attributed["grind_url"]
        and attributed["fit"] == "Fits"
        and any("one-off" in reason for reason in attributed["reasons"])
        and product["one_off"] is True
        and product["delta"] != "Price comparison pending"
    ):
        tests.append(
            {
                "slot": attributed["slot"],
                "task": attributed["task"],
                "title": "Test how visible the purchase terms are",
                "signal": explanation,
                "hypothesis": "Showing the one-off purchase option beside the price may help shoppers recognise they can buy without subscribing.",
                "design": "Compare the current page with a version adding only a truthful buy-once label. Randomise sessions and hold certification, destination and price fixed.",
                "metric": "Share correctly identifying the one-off purchase option without help.",
                "stop": "Reject if recognition fails to improve or subscription confusion increases. This does not measure ChatGPT ranking.",
            }
        )
    if attributed and any(r["grind_first"] and r["surface"] == "ChatGPT Search" for r in rows):
        explanation += (
            " Another ChatGPT answer picked Grind first. Compare the conditions separately."
        )
    additional = []
    for p in study.board.pages:
        f = p.finding
        if (
            f
            and f.kind != "Brand"
            and f.match != "Different product"
            and (not f.pack or f.pack == 10)
        ):
            additional.append(
                {
                    "label": p.label,
                    "url": p.url,
                    "detail": f"{f.kind} · {f.match} · {f.availability if f.kind == 'Retailer' else 'Context only'} · {f.checked[:10]}",
                }
            )
    return {
        **product,
        "observations": rows,
        "destinations": {
            "torrie": sum(bool(r["torrie_url"]) for r in rows),
            "grind": sum(bool(r["grind_offer_url"]) for r in rows),
        },
        "tests": tests,
        "explanation": explanation,
        "sources": sources(),
        "coverage": additional,
        "revision": study.board.stamp,
    }


def report(study, entries, *, ideas=False):
    data = intelligence(study, entries)
    if not data:
        return {
            "title": "Competitor intelligence",
            "answer": "This comparison requires a UK Grind decaf pod campaign.",
        }
    if ideas:
        parts = [
            t["title"]
            + ". "
            + t["signal"]
            + " "
            + t["hypothesis"]
            + " "
            + t["design"]
            + " "
            + t["metric"]
            + " "
            + t["stop"]
            + " "
            + t.get("followup", "")
            for t in data["tests"]
        ]
        answer = (
            "\n\n".join(parts)
            or "No supported test yet. Review a recommended product, its destination and the relevant catalogue variants first."
        )
    else:
        answer = (
            data["explanation"]
            + " "
            + data["delta"]
            + " before delivery. Price and link specificity are observed differences. The ranking mechanism is unknown. Check the individual answers before drawing conclusions."
        )
        if data["observations"]:
            answer += "\n\n" + "\n".join(
                f"{o['surface']} · {o['label']} ({o['track']}) — Torrié {o['torrie']}, Grind {o['grind']}."
                for o in data["observations"][:6]
            )
        if not data["observations"]:
            answer = "No eligible reviewed answers yet. " + data["delta"] + " before delivery."
    return {
        "title": "Testable hypotheses" if ideas else "Torrié and Grind",
        "answer": answer,
        "sources": data["sources"],
        "competition": data,
    }

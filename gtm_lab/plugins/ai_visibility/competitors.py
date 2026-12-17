"""A dated UK product comparison, grounded in the active project's reviewed answers."""

import re
from urllib.parse import urlsplit

from .collection import DOTS, tasks
from .discovery import supported
from .feedback import destination, reconcile
from .identity import listings

REVIEW_DATE = "2026-12-17"
TORRIE = "https://www.torriecoffee.co.uk/products/decaf-biodegradable-nespresso-pods"
TASTER = "https://grind.co.uk/products/taster-pack-pods"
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


def comparison(study):
    """The dated price comparison is independent of the assistant's quoted prices."""
    direct = next(
        (
            i
            for i in listings(study.board)
            if i["url"] == TASTER and i["blend"] == "House decaf" and i["pack"] == 10
        ),
        None,
    )
    reviewed = next((p for p in study.board.pages if p.url == TASTER and p.finding), None)
    price = 475
    basis = "Dated product page"
    if reviewed:
        if (
            not direct
            or direct["conflict"]
            or direct["availability"] != "Order option"
            or not direct["price"]
        ):
            price = None
            basis = "Recheck this project’s ten-pack evidence"
        else:
            price = int(direct["price"][1:].replace(".", ""))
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
            "One box",
            "£4.49 · 44.9p per pod",
            f"£{price / 100:.2f} · {price / 10:.1f}p per pod"
            if price is not None
            else "Check offer",
        ),
        ("Offer", "One-off purchase", "Explicit “Buy once” option", "Choose blend and add to cart"),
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
    return {"delta": delta, "basis": basis, "rows": rows, "date": REVIEW_DATE}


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


def stated_reasons(row):
    """Return only attributed categories. Never pass free-form answer text to the analyst."""
    for line in row["text"].splitlines():
        if not re.match(r"^\s*(?:1[.)]\s*)?torri[eé]\s*[-–—:]", line, re.IGNORECASE):
            continue
        s = line.casefold()
        if re.search(r"\b(?:not|no|never|lack\w*|without|unverified|but|grind)\b|n['’]t\b", s):
            continue
        if not re.search(r"\b(?:i (?:particularly )?like|i prefer|best (?:overall )?match)\b", s):
            continue
        reasons = []
        if re.search(r"home[ -]compostable certification|t[üu]v", s):
            reasons.append("explicit home-compostability certification")
        if re.search(r"one[ -]off purchase|buy once", s):
            reasons.append("a clear one-off purchase option")
        if reasons:
            return reasons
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


def observations(study, entries, feedback):
    by_task = tasks(study)
    exact_links = {TASTER}
    exact_links.update(
        i["variant_url"]
        for i in listings(study.board)
        if i["url"] == TASTER and i["blend"] == "House decaf" and i["variant_url"]
    )
    observations = []
    for r in sorted(entries, key=lambda x: x.get("observed_at", ""), reverse=True):
        task = by_task.get(r.get("task"))
        current = feedback["current"].get(r.get("slot"))
        if (
            not task
            or not current
            or task["surface"] == DOTS
            or r["prompt"] != task["prompt"]
            or r["surface"] != task["surface"]
        ):
            continue
        tor = selected(m for m in r["matches"] if is_torrie(m))
        grind = selected(
            m
            for m in r["matches"]
            if destination(m) in exact_links
            and m["result"]["state"] not in {"Conflict", "Ambiguous"}
            and all(
                n == "10"
                for n in re.findall(
                    r"\b(\d+)[ -]*(?:pods?|capsules?|pack)\b", m["quote"].casefold()
                )
            )
            and re.search(r"\bgrind\b", m["quote"], re.IGNORECASE)
            and re.search(r"\bhouse (?:blend )?decaf\b", m["quote"], re.IGNORECASE)
        )
        reason = (
            stated_reasons(r)
            if tor
            and tor["role"] == "Recommended"
            and tor["pick"]
            and task["surface"] == "ChatGPT Search"
            else []
        )
        gs = status(grind)
        if not grind and r["review"]["label"] == "absent":
            gs = "Brand absent"
        observations.append(
            {
                "slot": r["slot"],
                "task": r["task"],
                "label": task["label"],
                "surface": task["surface"],
                "track": task["track"],
                "date": r["observed_at"][:10],
                "torrie": status(tor),
                "torrie_url": destination(tor) if tor else "",
                "grind_url": destination(grind) if grind else "",
                "fit": task["fit"],
                "grind": gs,
                "reasons": reason,
                "first": bool(tor and tor["pick"]),
                "grind_first": bool(grind and grind["pick"]),
            }
        )
    return observations


def hypotheses(study, entries, feedback, rows):
    """A rule must be supported by the specific observation and current, reviewed catalogue."""
    tests = []
    seen = set()
    by_slot = {r["slot"]: r for r in entries}
    items = listings(study.board)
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
            if (
                not url
                or url != offer["url"]
                or urlsplit(url).query
                or not offer["variant_url"]
                or offer["availability"] != "Order option"
            ):
                continue
            if len({i["blend"] for i in items if i["url"] == url}) < 2 or offer["id"] in seen:
                continue
            if not re.search(
                r"\b" + offer["blend"].split()[0] + r" (?:blend )?decaf\b",
                m["quote"],
                re.IGNORECASE,
            ):
                continue
            seen.add(offer["id"])
            tests.append(
                {
                    "task": row["task"],
                    "title": "Open the recommended blend directly",
                    "signal": f"{row['surface']} recommended {offer['blend']} ({offer['sku']}). The link points to a shared product page and does not specify a blend.",
                    "hypothesis": "A link that preselects the recommended blend may reduce wrong-blend landings.",
                    "design": "First verify both URLs in clean sessions. Randomly split matched visits between the original link and the variant link. Keep price, copy and stock fixed.",
                    "metric": "Share of visits showing the recommended blend before any click. Track wrong-blend basket additions separately.",
                    "stop": "Reject if the variant fails to persist or a powered comparison shows no improvement. Measure AI ranking separately.",
                    "control": url,
                    "variant": offer["variant_url"],
                    "followup": f"If preselection works, test discoverability separately. With merchant approval, change only the {offer['blend']} product URL in one feed. After confirmed ingestion, repeat fixed and held-out prompts against an unchanged comparison blend. Measure exact-variant links per eligible answer, including absences. No relative improvement weakens the hypothesis.",
                }
            )
    return tests


def intelligence(study, entries, feedback=None):
    if not supported(study.data.brief):
        return None
    feedback = feedback or reconcile(study, entries, study.board)
    rows = observations(study, entries, feedback)
    tests = hypotheses(study, entries, feedback, rows)
    product = comparison(study)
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
        and attributed["fit"] == "Fits"
        and any("one-off" in reason for reason in attributed["reasons"])
        and product["delta"] != "Price comparison pending"
    ):
        tests.append(
            {
                "task": attributed["task"],
                "title": "Test how visible the purchase terms are",
                "signal": explanation,
                "hypothesis": "Showing the one-off purchase option beside the price may help shoppers recognise that a subscription is optional.",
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
            "grind": sum(bool(r["grind_url"]) for r in rows),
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

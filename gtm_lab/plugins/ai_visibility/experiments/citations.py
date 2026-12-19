"""Read-only comparison of ranked recommendations and variant-specific citations."""

import re
from itertools import combinations

from .. import competitors
from ..identity import variant_listings
from ..merchant_pages import SKUS, TORRIE
from . import commercial
from . import variant_probe as probe

TITLE = "Variant citations and Torrié comparison"
THEMES = {
    "After-dinner flavour": r"chocolate|caramel|spice|hazelnut|roast|intensity|flavour",
    "Certification": r"certifi\w*|t[üu]v",
    "One-off terms": r"one[- ]off|buy[- ]once",
}


def pick_themes(text, brand):
    """Count phrases in a named choice paragraph, never in adjacent products or instructions."""
    text = re.sub(r"\s{0,8}\[Highlight (?:start|end)\]\s{0,8}", " ", text, flags=re.IGNORECASE)
    text = re.sub(
        r"(?i)(I(?:['’]d| would) (?:pick|buy)(?: the)?|My pick is)[ \t]*\n[ \t]*", r"\1 ", text
    )
    for line in text.casefold().splitlines():
        match = re.search(
            r"\b(?:i(?:['’]d| would) (?:pick|buy)|my pick is)\s+(?:the )?(.{1,420})", line
        )
        if not match:
            continue
        phrase = re.split(r", though |, but |\bhowever\b", match[1])[0]
        if re.search(
            r"\b(?:not|never|unverified|lack\w*|uncertain|(?:no|without) (?:\w+ ){0,2}certification)\b|n['’]t\b",
            phrase,
        ):
            continue
        if brand == "Torrié":
            valid = re.match(r"torri[eé]\b", phrase) and not re.search(r"\bgrind\b", phrase)
        else:
            valid = re.match(
                r"(?:grind\b|10 pod box .{0,70}direct from grind\b)", phrase
            ) and not re.search(r"\btorri[eé]\b", phrase)
        if not valid:
            continue
        return [
            label
            for label, pattern in THEMES.items()
            if re.search(pattern, phrase)
            and (label != "After-dinner flavour" or re.search(r"after[- ]dinner", line))
        ]
    return []


def observation(answer, row):
    organic = sorted(
        (m for m in row.get("matches", []) if m["role"] == "Recommended"),
        key=lambda m: m["rank"] or 99,
    )
    rivals = [
        (m, p)
        for m, p in zip(organic, answer["products"], strict=True)
        if competitors.names_torrie(m)
    ]
    first = any(m["rank"] == 1 for m, _ in rivals)
    pick = any(m["pick"] for m, _ in rivals)
    brand = ("Torrié" if pick else "Grind") if pick != answer["picked"] else None
    return {
        "slot": answer["slot"],
        "surface": answer["surface"],
        "torrie": bool(rivals),
        "first": first,
        "picked": pick,
        "exact": any(competitors.is_torrie(m) and not p["flags"] for m, p in rivals),
        "picked_exact": any(
            m["pick"] and competitors.is_torrie(m) and not p["flags"] for m, p in rivals
        ),
        "grind": any(p["target"] for p in answer["products"]),
        "grind_first": answer["rank"] == 1,
        "grind_pick": answer["picked"],
        "choice": brand,
        "themes": pick_themes(row["text"], brand) if brand else [],
    }


def totals(rows):
    fields = ("torrie", "first", "picked", "exact", "grind", "grind_first", "grind_pick")
    return {"n": len(rows), **{key: sum(r[key] for r in rows) for key in fields}}


def benchmark(study, entries, comparison, protocol):
    indexed = study.indexed(entries)
    groups = {}
    for arm in ("baseline", "variant"):
        rows = [
            observation(a, indexed[a["slot"]])
            for b in comparison["blocks"]
            if b["case"] == getattr(study.data.replication, arm)
            for a in b["answers"]
        ]
        groups[arm] = {
            "label": protocol[arm],
            "counts": totals(rows),
            "platforms": [
                {"surface": s, **totals([r for r in rows if r["surface"] == s])}
                for s in protocol["surfaces"]
            ],
            "both": totals([r for r in rows if r["torrie"] and r["grind"]]),
            "themes": {
                brand: {
                    label: [
                        r["slot"] for r in rows if r["choice"] == brand and label in r["themes"]
                    ]
                    for label in THEMES
                }
                for brand in ("Torrié", "Grind")
            },
            "answers": [r for r in rows if r["torrie"] or r["grind"]],
        }
    return groups


def representation(state):
    """HTML and imported feed checks are distinct from the links assistants actually chose."""
    result = []
    for brand, link in (("torrie", TORRIE), ("grind", probe.URLS["house"])):
        page = state["pages"].get(brand, {})
        feed = state["feeds"].get(brand)
        if not feed:
            status = "No export reviewed"
        elif feed["checked"] != state["checked"]:
            status = "Stale export · compare again"
        elif feed["issues"]:
            status = "Review export · " + " · ".join(feed["issues"])
        else:
            status = "No detected conflicts in export" + (
                " · unknowns remain" if feed["unknown"] else ""
            )
        valid = (
            not page.get("error") and page.get("sku") == SKUS[brand] and page.get("link") == link
        )
        result.append(
            {
                "name": "Torrié Decaf" if brand == "torrie" else "Grind House Decaf",
                "feed": status,
                "page": {
                    k: page[k]
                    for k in (
                        "sku",
                        "link",
                        "schema",
                        "variants",
                        "canonical",
                        "price",
                        "currency",
                        "gtin",
                        "buy",
                        "stock",
                    )
                }
                if valid
                else None,
            }
        )
    return result


def drafts(study, lines):
    """An exact published offer for the SKU is a prerequisite for proposing a target."""
    shared = probe.URLS["shared"]
    page = next((p for p in study.board.pages if p.url == shared), None)
    if not page or not page.check or page.check.status != "Signals found":
        return []
    result = []
    for arm, (name, sku) in probe.TARGETS.items():
        supported = [r for r in lines if r["expected"] == name]
        if not supported:
            continue
        url = probe.URLS[arm]
        items = [i for i in variant_listings(study.board) if i["url"] == shared and i["sku"] == sku]
        offers = [
            o for o in page.check.offers if o.sku == sku or shared + "?variant=" + o.selector == url
        ]
        if len(items) != 1 or len(offers) != 1:
            continue
        item, offer = items[0], offers[0]
        if (
            item["variant_url"] != url
            or item["conflict"]
            or offer.sku != sku
            or offer.pack != 10
            or offer.blend.casefold() != name.casefold()
            or shared + "?variant=" + offer.selector != url
            or offer.availability != "In stock"
            or not re.fullmatch(r"£[0-9]+\.\d{2}", offer.price)
            or offer.price != item["price"]
        ):
            continue
        result.append(
            {
                "arm": arm,
                "name": name,
                "sku": sku,
                "title": f"Grind {name} coffee pods · 10 pods",
                "url": url,
                "original": shared,
                "price": offer.price,
                "draft": {
                    "@type": "Product",
                    "name": f"Grind {name} coffee pods · 10 pods",
                    "brand": {"@type": "Brand", "name": "Grind"},
                    "sku": sku,
                    "url": url,
                    "offers": {
                        "@type": "Offer",
                        "url": url,
                        "price": offer.price.removeprefix("£"),
                        "priceCurrency": "GBP",
                    },
                },
                "checked": page.check.at,
                "shared": sorted({r["slot"] for r in supported if r["link"] == "shared"}),
                "exact": sorted({r["slot"] for r in supported if r["link"] == arm}),
            }
        )
    return result


def replay(study, impact):
    """Full adoption on selected platforms is a ceiling. Preserve every original pick and rank."""
    lines = [r for r in impact["lines"] if r["link"]]
    variants = drafts(study, lines)
    targets = {v["name"]: v["arm"] for v in variants}
    surfaces = sorted(
        {r["surface"] for r in lines if r["link"] == "shared" and r["expected"] in targets}
    )
    initial = next(s for s in impact["scenarios"] if s["mode"] == "initial" and s["saved"] is None)
    scenarios = []
    for size in range(len(surfaces) + 1):
        for adopted in combinations(surfaces, size):
            changed = [
                {**r, "link": targets[r["expected"]]}
                if r["surface"] in adopted and r["link"] == "shared" and r["expected"] in targets
                else r
                for r in lines
            ]
            scenarios.append(
                {
                    "platforms": list(adopted),
                    "direct": commercial.count([r for r in changed if r["link"] != "shared"]),
                    "unrepaired": commercial.score(changed, initial["before"]["selected"])["cards"],
                    "repaired": commercial.score(changed, initial["after"]["selected"]),
                }
            )
    return {
        "origin": "simulation",
        "variants": variants,
        "surfaces": surfaces,
        "scenarios": scenarios,
        "scored": impact["scored"],
        "excluded": impact["related"]["cards"] - len(lines),
        "basis": impact["basis"],
        "repair": impact["repair"],
        "revision": impact["revision"],
    }


def report(study, entries):
    try:
        comparison, protocol = commercial.paired(study, entries)
    except ValueError as error:
        return {"title": TITLE, "answer": str(error)}
    groups = benchmark(study, entries, comparison, protocol)
    data = commercial.estimate(study, entries, comparison, protocol)
    model = replay(study, data["impact"]) if data.get("impact") else None
    paused = (study.merchant.get("variant_probe") or {}).get("state") == "restricted"
    v = groups["variant"]
    counts = v["counts"]
    base = groups["baseline"]["counts"]
    by_platform = ", ".join(f"{p['surface']} {p['first']}/{p['n']}" for p in v["platforms"])
    answer = (
        f"{protocol['evidence']} · Torrié ranked first in {counts['first']}/{counts['n']} answers for “{v['label']}” ({by_platform}), compared with {base['first']}/{base['n']} for “{groups['baseline']['label']}”. "
        f"It was the explicit pick in {counts['picked']} and Grind in {counts['grind_pick']} on the second question. "
        f"Of {counts['torrie']} answers recommending Torrié, {counts['exact']} included its dedicated decaf URL."
    )
    pages = representation(study.merchant)
    missing = sum(1 for row in v["answers"] if row["picked"] and not row["picked_exact"])
    if missing:
        answer += f" Torrié picks without a confirmed product link · {missing}."
    counter = [
        r["slot"] for r in v["answers"] if r["exact"] and r["grind_pick"] and not r["picked"]
    ]
    if counter:
        answer += f" Grind was picked despite an exact Torrié link in {', '.join(counter)}."
    if counts["picked"]:
        themes = v["themes"]["Torrié"]
        answer += f"\n\nTorrié choice passages mentioned after-dinner flavour in {len(themes['After-dinner flavour'])}/{counts['picked']} picks, certification in {len(themes['Certification'])} and one-off terms in {len(themes['One-off terms'])}."
        if counts["grind_pick"]:
            grind = v["themes"]["Grind"]
            answer += f" For Grind, the corresponding counts were {len(grind['After-dinner flavour'])}, {len(grind['Certification'])} and {len(grind['One-off terms'])} of {counts['grind_pick']} picks."
    answer += " These observations cannot establish ranking causes or a working checkout."
    steps = [
        "Compare the title, exact link, displayed blend and submitted SKU in merchant-approved staging. Hold any change that breaks a saved preference or another blend.",
        "If a reviewed feed already supplies the exact URL, keep it. Test one visible variant link at a time with the same title, offer, group canonical and claims. Check ingestion before repeating the study.",
        "On fresh paired questions, count exact Grind citations per eligible answer, correct landings and explicit picks separately. Keep the machine controls. Stop on incompatible recommendations.",
    ]
    if counts["picked"]:
        steps.append(
            "Separately test verified home-composting evidence beside the relevant SKU, then one-off terms. Compare after-dinner and neutral prompts with prices fixed. Withhold certification wording until it is substantiated for that pack."
        )
    if all(p["page"] for p in pages):
        rival, grind = (p["page"] for p in pages)
        if rival["schema"] == "Product" and grind["schema"] == "ProductGroup":
            answer += "\n\nTorrié has a dedicated decaf page. Grind already lists the House Decaf URL inside its product group. Test whether a visible link to that same variant changes which URL is cited."
    if model:
        start, end = model["scenarios"][0], model["scenarios"][-1]
        answer += (
            f"\n\nIn a fresh-profile simulation with the storefront repaired, replacing eligible shared citations with exact links would move correct selections from {start['repaired']['cards']} to {end['repaired']['cards']} of {model['scored']['cards']}. "
            "This assumes full adoption and unchanged rankings. Test link choice separately from product wording."
        )
        if model["surfaces"]:
            lifts = [
                (scenario["direct"]["cards"] - start["direct"]["cards"], scenario["platforms"][0])
                for scenario in model["scenarios"]
                if len(scenario["platforms"]) == 1
            ]
            gain, surface = max(lifts)
            steps.insert(
                1,
                f"Start with {surface} for coverage. Eligible shared recommendations on this platform · {gain}. Hold price and copy fixed and check the linked SKU. If exact citation frequency stays flat after verified ingestion, investigate how the platform selects URLs.",
            )
        if not model["surfaces"]:
            answer += " No supported shared link is available to change."
    else:
        answer += "\n\n" + data["answer"]
    if paused:
        answer += " Public checks remain paused."
    return {
        "title": TITLE,
        "answer": answer,
        "citations": {
            "evidence": protocol["evidence"],
            "total": protocol["reviewed"],
            "groups": groups,
            "steps": steps,
            "counterexamples": counter,
            "model": model,
            "hold": None if model else data["answer"],
            "pages": pages,
            "checked": study.merchant["checked"],
            "restricted": paused,
            "research": competitors.REVIEW_DATE,
            "sources": competitors.sources()[:3],
        },
    }

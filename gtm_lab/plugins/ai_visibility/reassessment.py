"""Replay eligible organic recommendations against this project's reviewed listings."""

from collections import defaultdict
from urllib.parse import urlsplit

from . import feedback, replication
from .competitors import is_torrie
from .hypotheses import landing_test
from .identity import variant_listings
from .recommendations import compare


def _classify(line, current, inventory):
    url = feedback.destination(line)
    if current["state"] in ("Conflict", "Ambiguous"):
        return "Conflict", None
    if not url:
        return "No destination", None
    if current["state"] != "Listing match" or len(current["candidates"]) != 1:
        return "Unresolved", None
    item = inventory[current["candidates"][0]["id"]]
    if item["conflict"]:
        return "Conflict", None
    if url == item["variant_url"]:
        return "Variant link", item
    if url != item["url"]:
        return "Unresolved", None
    if item["kind"] == "Brand" and (
        item["variant_url"] or sum(other["url"] == url for other in inventory.values()) > 1
    ):
        return "Shared page", item
    return "Listing", item


def _ideas(study, lines, inventory, rivals):
    """Group supporting records without treating duplicate cards as independent trials."""
    result = []

    def add(kind, title, refs, claim, rival, design, metric, stop):
        result.append(
            {
                "kind": kind,
                "title": title,
                "slots": sorted(set(refs)),
                "hypothesis": claim,
                "rival": rival,
                "design": design,
                "metric": metric,
                "stop": stop,
            }
        )

    conflicts = [r["slot"] for r in lines if r["flags"] or r["route"] == "Conflict"]
    if conflicts:
        add(
            "integrity",
            "Check conflicting product cards",
            conflicts,
            "A card may combine the wrong seller, price or brand with a relevant recommendation.",
            "The card may represent a different pack, merchant or observation time.",
            "Repeat the flagged questions. Compare each card with its own seller, pack count, brand and one-off price at the same time.",
            "Disagreements per comparable card. Record missing links separately.",
            "Consistent same-pack agreement weakens the mismatch explanation. Hold disputed offers out of purchase advice.",
        )
    shared = defaultdict(dict)
    picked = defaultdict(list)
    for r in lines:
        if not r["item"] or r["flags"]:
            continue
        if r["route"] == "Shared page":
            shared[r["item"]][r["slot"]] = {"surface": r["surface"], "task": r["slot"]}
        if r["route"] == "Variant link" and r["pick"]:
            picked[r["item"], r["surface"]].append(r["slot"])
    for key, support in sorted(shared.items(), key=lambda x: -len(x[1])):
        item = inventory[key]
        if (
            item["pack"] == 10
            and item["sku"]
            and item["variant_url"]
            and item["availability"] == "Order option"
        ):
            test = landing_test(item, support, study.merchant)
            if (study.merchant.get("variant_probe") or {}).get("state") == "restricted":
                test["design"] = (
                    "Public checks paused. Arrange a merchant-approved environment. "
                    + test["design"]
                )
            add(
                "landing",
                test["title"],
                support,
                test["hypothesis"],
                test["rival"],
                test["design"],
                test["metric"],
                test["stop"],
            )
            result[-1].update(control=test["control"], variant=test["variant"])
    for surface, refs in rivals.items():
        if len(set(refs)) < 2:
            continue
        add(
            "certification",
            f"Test certification wording on {surface}",
            refs,
            "Making substantiated home-composting certification easier to find may improve Grind’s first-pick rate against Torrié.",
            "The competing price, flavour or clearer purchase terms could explain the repeated Torrié picks.",
            "Verify the exact pack’s certification first. In a private simulation vary only the prominence of that evidence. Keep price, flavour, seller and prompts fixed.",
            "Explicit Grind picks per eligible answer on held-out shopping questions.",
            "Drop this test if certification cannot be supported. No meaningful gain in a powered holdout weakens the hypothesis.",
        )
    for (key, surface), refs in picked.items():
        item = inventory[key]
        if len(set(refs)) < 2 or not all(
            "after dinner" in study.plan[k]["prompt"].casefold() for k in refs
        ):
            continue
        add(
            "occasion",
            f"Test the occasion on {surface}",
            refs,
            f"An after-dinner occasion may favour {item['blend']} over other decaf blends.",
            "A stable platform preference or the available seller mix may explain the recurring choice.",
            "Randomise after-dinner and occasion-neutral questions in fresh sessions. Hold machine, home composting, budget and pack size fixed.",
            f"Explicit {item['blend']} picks per eligible answer, including misses.",
            "Similar pick rates across adequately powered arms weaken the occasion explanation.",
        )
    return result


def report(study, entries, *, comparison=None, protocol=None, replay=None, compact=False):
    title = "Catalogue reassessment"
    if not study.data.replication:
        return {
            "title": title,
            "answer": "Use a frozen cross-platform study to reassess paired answers.",
        }
    comparison = comparison or compare(study, entries)["comparison"]
    protocol = protocol or replication.report(study, entries, comparison=comparison).get(
        "replication"
    )
    if not protocol:
        return {"title": title, "answer": "Check the frozen schedule before reconciling evidence."}
    replay = replay or feedback.reconcile(study, entries, study.board)
    inventory = {item["id"]: item for item in variant_listings(study.board)}
    rows = study.indexed(entries)
    valid = {
        p["surface"]: set(
            next(metric["rounds"] for metric in p["metrics"] if metric["metric"] == "picked")
        )
        for p in protocol["platforms"]
    }
    lines = []
    rivals = defaultdict(list)
    signals = defaultdict(list)
    for block in comparison["blocks"]:
        if block["fit"] != "Fits":
            continue
        for answer in block["answers"]:
            slot = answer["slot"]
            surface = answer["surface"]
            if block["repeat"] not in valid[surface]:
                continue
            row = rows[slot]
            arm = "baseline" if row["case"] == study.data.replication.baseline else "variant"
            signals[surface, arm].append(answer)
            current = replay["current"].get(slot, [])
            organic = sorted(
                (
                    (i, m)
                    for i, m in enumerate(row.get("matches", []))
                    if m["role"] == "Recommended"
                ),
                key=lambda x: x[1]["rank"] or 99,
            )
            for (i, m), product in zip(organic, answer["products"], strict=True):
                if (
                    arm == "variant"
                    and m["pick"]
                    and "compost" in row["prompt"].casefold()
                    and is_torrie(m)
                ):
                    rivals[surface].append(slot)
                now = current[i]
                route, item = _classify(m, now, inventory)
                if (
                    not product["target"]
                    and urlsplit(feedback.destination(m) or "").hostname != "grind.co.uk"
                    and not (item and item["kind"] == "Brand")
                ):
                    continue
                flags = list(product["flags"])
                if (
                    product["displayed"]
                    and item
                    and not any("Displayed" in flag for flag in flags)
                    and item["price"]
                    and product["displayed"].split(" · ")[0] != item["price"]
                ):
                    flags.append(
                        f"Displayed {product['displayed']} vs {item['price']} on the linked listing. Check sellers separately"
                    )
                lines.append(
                    {
                        "slot": slot,
                        "surface": surface,
                        "arm": arm,
                        "rank": m["rank"],
                        "pick": m["pick"],
                        "before": m["result"]["state"],
                        "after": now["state"],
                        "route": route,
                        "item": item["id"] if item else None,
                        "blend": item["blend"] if item else "",
                        "flags": flags,
                        "captured": row.get("catalogue", ""),
                        "url": feedback.destination(m) or "",
                    }
                )
    summary = []
    for p in protocol["platforms"]:
        surface = p["surface"]
        for arm in ("baseline", "variant"):
            answers = signals[surface, arm]
            records = [r for r in lines if r["surface"] == surface and r["arm"] == arm]
            matched = {r["slot"] for r in records if r["item"]}
            before = {r["slot"] for r in records if r["before"] == "Listing match"}
            top = next(metric for metric in p["metrics"] if metric["metric"] == "top3")[arm]
            summary.append(
                {
                    "surface": surface,
                    "arm": arm,
                    "n": len(answers),
                    "before": len(before),
                    "now": len(matched),
                    "added": len(matched - before),
                    "lost": len(before - matched),
                    "direct": len({r["slot"] for r in records if r["route"] == "Variant link"}),
                    "shared": len({r["slot"] for r in records if r["route"] == "Shared page"}),
                    "top": top["hits"],
                    "ranked": top["n"],
                    "picks": sum(a["picked"] for a in answers),
                    "verified": sum(a["verified"] for a in answers),
                }
            )
    support = {r["slot"] for r in lines}
    sources = []
    # Combine evidence for the same checked page and review stage. The action
    # still names a reviewed answer URL, including its exact selector.
    grouped = {}
    for link in sorted(replay["links"], key=lambda item: item["url"]):
        slots = sorted(
            {u["slot"] for u in link["uses"] if u["slot"] in support and u["role"] == "Recommended"}
        )
        url = link["url"]
        if not slots or urlsplit(url).hostname != "grind.co.uk" or not link["can_check"]:
            continue
        parent = link["page_url"]
        key = (parent, link["stage"])
        if key in grouped:
            source = grouped[key]
            source["slots"] = sorted(set(source["slots"]) | set(slots))
            continue
        page = next((p for p in study.board.pages if p.url == parent), None)
        check = page.check if page else None
        proposed = link["proposal"]
        variants = [
            {
                "blend": v["blend"],
                "sku": v["sku"],
                "url": v["variant_url"],
                "pack": v["pack"],
                "price": v["price"],
            }
            for v in inventory.values()
            if parent in (v["url"], v["variant_url"])
        ]
        if proposed:
            variants = [
                {
                    "blend": o.blend,
                    "sku": o.sku,
                    "url": parent + "?variant=" + o.selector,
                    "pack": o.pack,
                    "price": o.price,
                }
                for o in check.offers
            ]
        sources.append(
            {
                "url": url,
                "stage": link["stage"],
                "slots": slots,
                "variants": variants,
                "checked": check.at if check else "",
                "status": check.status if check else "",
                "digest": check.digest if check else "",
            }
        )
        grouped[key] = sources[-1]
    harms = protocol["harms"]
    ideas = [] if harms or protocol["next"] else _ideas(study, lines, inventory, rivals)
    added = sum(s["added"] for s in summary)
    if harms or protocol["next"]:
        advice = protocol["advice"]
    elif any(s["stage"] == "Ready for review" for s in sources):
        advice = "Review the merchant’s proposed SKUs before adding them to this project."
    elif any(s["stage"] == "New destination" for s in sources):
        advice = "Check the linked product page for pack, price and distinct blend selectors."
    elif any(s["stage"] == "Manual review" for s in sources):
        advice = (
            "Open Digital coverage to resolve incomplete merchant evidence before adding a variant."
        )
    elif ideas:
        advice = ideas[0]["title"] + "."
    else:
        advice = "Inspect unresolved destinations and missing source evidence."
    limits = "Original ranks, picks and reviews stay frozen. Verified offers also require current listing evidence. A listing match cannot establish the selected blend on arrival, stock, checkout or a ranking cause."
    return {
        "title": title,
        "answer": f"{protocol['evidence']}. {added} additional answers linked to reviewed listings. {advice}",
        "reassessment": {
            "revision": study.board.stamp,
            "baseline": protocol["baseline"],
            "variant": protocol["variant"],
            "summary": summary,
            "lines": lines[:16] if compact else lines,
            "omitted": max(0, len(lines) - 16) if compact else 0,
            "sources": sources,
            "ideas": ideas,
            "limits": limits,
            "advice": advice,
            "harms": harms,
            "excluded": len(protocol["issues"]),
        },
    }

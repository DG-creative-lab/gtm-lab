"""Generate and order falsifiable experiments from eligible campaign observations."""

import re
from urllib.parse import urlsplit

from .collection import tasks
from .commerce.links import offer_destinations
from .experiments.landing import summary
from .feedback import destination
from .identity import listings
from .merchant_pages import HOUSE, TASTER, landing, visible_selection
from .protocols import link_note, selection_note, snapshot
from .query_plans import SEARCHES


def destinations(study, entries, feedback, rows):
    """A rule must be supported by the specific observation and current, reviewed catalogue."""
    seen = {}
    by_slot = {r["slot"]: r for r in entries}
    known_tasks = tasks(study)
    items = listings(study.board)
    for row in rows:
        if row["fit"] != "Fits":
            continue
        r = by_slot[row["slot"]]
        known = known_tasks.get(row["task"])
        if known and r.get("prompt") != known["prompt"]:
            continue
        for m, now in zip(r["matches"], feedback["current"][r["slot"]], strict=True):
            if (
                m["role"] != "Recommended"
                or now["state"] != "Listing match"
                or len(now["candidates"]) != 1
            ):
                continue
            offer = now["candidates"][0]
            url = destination(m)
            base = offer.get("base_url") or offer["url"]
            variant = offer["url"] if offer.get("base_url") else offer["variant_url"]
            if (
                not url
                or offer["pack"] != 10
                or not offer["sku"]
                or url != base
                or urlsplit(url).query
                or not variant
                or offer["availability"] != "Order option"
            ):
                continue
            if len({i["blend"] for i in items if url in offer_destinations(i)}) < 2:
                continue
            if not re.search(
                r"\b" + offer["blend"].split()[0] + r" (?:blend )?decaf\b",
                m["quote"],
                re.IGNORECASE,
            ):
                continue
            normalized = {**offer, "url": base, "variant_url": variant}
            seen.setdefault(offer["id"], (normalized, {}))[1][row["task"]] = row
    return seen.values()


def feed_gate(state):
    feed = state.get("feeds", {}).get("grind")
    if not feed:
        return "No export supplied. Verify the submitted item URL before considering any edit."
    if feed["checked"] != state["checked"]:
        return "The export predates the page check. Reimport it before drawing conclusions."
    if feed["issues"] == ["Shared link omits House Decaf"]:
        return "The export uses the shared URL. Resolve any unknown fields and verify landing behaviour first."
    if feed["issues"]:
        return "Resolve export discrepancies before isolating a link change."
    return "The checked export already points to House Decaf. Trace the assistant’s cited URL before proposing an edit."


def landing_test(offer, support, state):
    row = next(iter(support.values()))
    blend = offer["blend"]
    specific = (
        offer["url"] == TASTER
        and offer["sku"] == "PODTRIAL-D"
        and offer["variant_url"] == HOUSE
        and blend == "House decaf"
    )
    pair = (state.get("browser") or {}) if specific else {}
    gap = pair.get("variant") in ("House", "Other blend")
    same = pair.get("variant") == pair.get("grind") == "House Decaf"
    signal = f"{row['surface']} recommended {blend} ({offer['sku']}) and linked to the shared page."
    gate = "Check the merchant’s submitted destination first."
    if specific:
        signal += f" {state['checked'][:10]} · {landing(state)} {visible_selection(state)}"
        gate = feed_gate(state)
    test = {
        "kind": "landing",
        "task": row["task"],
        "tasks": sorted(support),
        "records": [
            {"task": task, "slot": support[task]["slot"]}
            for task in sorted(support)
            if support[task].get("slot")
        ],
        "title": "Check why the storefront shows another blend"
        if gap
        else "Verify the recommended blend on arrival",
        "signal": signal,
        "hypothesis": f"The selector may fail to display {blend} reliably on a fresh visit."
        if gap
        else f"Preselecting {blend} may increase correct landings compared with the shared page.",
        "rival": "An earlier visit or saved preference may determine the visible blend regardless of the URL.",
        "design": "Open each URL in its own clean session. Counterbalance order within device and day. Record the displayed blend before interaction, then repeat in returning sessions as a separate check.",
        "metric": f"Visits showing {blend} before any click divided by all assigned visits, separately for each URL. Record unclear and failed loads.",
        "stop": "Consistently correct selector landings in fresh sessions weaken the failure explanation. If both URLs fail, investigate storefront selection first."
        if gap
        else "No improvement in correct landings in an adequately powered comparison weakens the link explanation.",
        "guard": "Check that other blends still open correctly. Never add a product to a basket.",
        "confidence": "Limited · one visible comparison"
        if pair
        else "Limited · visible selection unverified",
        "why": "A possible wrong-blend purchase makes this a low-cost safety check before any destination change."
        if not same
        else "Both URLs already displayed House Decaf. Recheck only if a discrepancy recurs.",
        "reconsider": "If clean sessions reliably open the right blend, move on to the source of the shared link.",
        "control": offer["url"],
        "variant": offer["variant_url"],
        "followup": gate
        + " Only after reliable selection, a confirmed shared submission and merchant approval, vary one feed destination. Confirm ingestion. Compare exact links per eligible answer, including absences, against an unchanged blend on fixed and held-out prompts. No relative improvement weakens the visibility prediction.",
        "order": 0 if gap else 5 if same else 1,
    }
    if specific and (result := state.get("landing_result")):
        resolved = result["decision"] in {"both", "selector"}
        test.update(
            signal=f"{signal} Controlled check · {summary(result)}",
            title="Review the source of the shared URL"
            if resolved
            else "Resolve the landing check",
            confidence="Limited · single desktop protocol",
            why=result["next"],
            reconsider="Repeat on another device and check other blends before proposing any change.",
            order=5 if resolved else 0,
        )
    return test


def catalogue_test(row, probe):
    checks = probe["checks"]
    default, selected, lookup = (checks[k] for k in ("default", "selected", "lookup"))
    if (
        default.get("sku") != "PODTRIAL-H"
        or any(
            r.get("sku") != "PODTRIAL-D" or r.get("blend") != "House Decaf"
            for r in [selected, lookup]
        )
        or selected.get("url") != TASTER
        or selected.get("variant_url")
        or selected.get("has_variant_url")
    ):
        return None
    return {
        "kind": "catalogue",
        "task": row["task"],
        "order": 2,
        "title": "Check whether the catalogue preserves the selected blend",
        "signal": f"{probe['checked'][:10]} · Grind UCP. {selection_note(probe)} {link_note(probe)} The reviewed answer also used the shared link. The assistant’s retrieval path is unknown.",
        "hypothesis": "Selecting House Decaf may change the returned SKU while leaving the shopper destination unchanged.",
        "rival": "A different response field or a later catalogue snapshot may already provide an exact variant link.",
        "design": "Compare the same product request with and without a House Decaf selection. Fix market, agent profile and protocol version. Alternate order across days and inspect both URL fields.",
        "metric": "Responses returning PODTRIAL-D with only a shared product link per request in each arm. Record missing responses separately.",
        "stop": "Consistent exact destinations for the selected SKU weaken the shared-link explanation.",
        "guard": "Read only. Never infer ChatGPT used UCP or follow a checkout link.",
        "confidence": "Limited · one catalogue snapshot",
        "why": "A low-cost read can distinguish a catalogue link gap from a storefront problem.",
        "reconsider": "If exact links are already returned, compare the platform’s citations with the submitted URLs.",
    }


def preference_test(study, rows, entries):
    by_slot = {entry["slot"]: entry for entry in entries}
    pair = []
    for prompt in SEARCHES.values():
        hits = [
            r
            for r in rows
            if r["surface"] == "ChatGPT Search"
            and r["track"] == "Exploratory"
            and r["fit"] == "Fits"
            and by_slot[r["slot"]].get("prompt") == prompt
        ]
        if len(hits) != 1:
            return None
        pair.append(hits[0])
    plain, compost = pair
    if plain["grind"] != "Brand absent" or not compost["grind"].startswith("#"):
        return None
    return {
        "kind": "visibility",
        "task": compost["task"],
        "tasks": [plain["task"], compost["task"]],
        "records": [{"task": r["task"], "slot": r["slot"]} for r in (plain, compost)],
        "order": 3,
        "title": "Repeat the home-composting comparison",
        "signal": f"ChatGPT Search · Grind was absent in the plain answer. House Decaf was {compost['grind']} with the preference. One exploratory answer per wording.",
        "hypothesis": "Adding the home-composting preference may increase House Decaf recommendations.",
        "rival": "Session variation or changes to available sellers may explain the difference.",
        "design": "Freeze paired prompts differing by one sentence. Randomise fresh sessions within day with the same market, model and settings. Reserve unseen paraphrases for confirmation.",
        "metric": "Answers recommending House Decaf per eligible completed answer in each arm, including absences. Report failures separately.",
        "stop": "Reject a useful increase if the held-out interval excludes the minimum worthwhile gain. An imprecise result stays unresolved.",
        "guard": "Audit pack, compatibility, price and subscription terms separately. Track unsuitable Vertuo endorsements as a negative control.",
        "confidence": "Exploratory · one matched prompt pair",
        "why": "This directly tests assistant visibility but needs repeated independent captures.",
        "reconsider": "If the contrast vanishes on new prompts, deprioritise wording as an explanation.",
    }


def wording_test(row):
    return {
        "kind": "terms",
        "task": row["task"],
        "order": 4,
        "title": "Test how visible the purchase terms are",
        "signal": f"{row['date']} · ChatGPT cited a clear one-off option for Torrié and also recommended Grind.",
        "hypothesis": "A truthful buy-once label beside the price may help shoppers recognise that a subscription is optional.",
        "rival": "Price or certification could explain the stated preference even when purchase terms are understood.",
        "design": "Randomise matched shoppers between two mock-ups differing only in the buy-once label. Hold price, certification and destination fixed.",
        "metric": "Shoppers correctly identifying a one-off purchase unaided per assigned shopper in each arm.",
        "stop": "Reject if recognition fails to improve in a powered test or subscription confusion increases.",
        "guard": "Verify one-off eligibility first. Keep mock-ups private and measure mistaken subscription choices.",
        "confidence": "Indirect · an assistant’s stated reason",
        "why": "Comprehension needs a shopper test. The stated reason alone cannot explain assistant ranking.",
        "reconsider": "Move this earlier if shoppers report subscription confusion.",
    }


def prioritise(study, entries, feedback, rows, product):
    tests = []
    for offer, support in destinations(study, entries, feedback, rows):
        test = landing_test(offer, support, study.merchant)
        tests.append(test)
        if (
            offer["sku"] == "PODTRIAL-D"
            and offer["variant_url"] == HOUSE
            and offer["blend"] == "House decaf"
            and (extra := catalogue_test(next(iter(support.values())), snapshot(study.merchant)))
        ):
            tests.append(
                {
                    **extra,
                    "tasks": sorted(support),
                    "records": [
                        {"task": task, "slot": support[task]["slot"]} for task in sorted(support)
                    ],
                }
            )
    if pair := preference_test(study, rows, entries):
        tests.append(pair)
    reasons = [
        r
        for r in rows
        if r["fit"] == "Fits"
        and r["grind"].startswith("#")
        and r["grind_offer_url"] == r["grind_url"]
        and any("one-off" in reason for reason in r["reasons"])
    ]
    if reasons and product["one_off"] is True and product["delta"] != "Price comparison pending":
        tests.append(
            {
                **wording_test(reasons[0]),
                "tasks": sorted({r["task"] for r in reasons}),
                "records": [{"task": r["task"], "slot": r["slot"]} for r in reasons],
            }
        )
    tests.sort(key=lambda t: (t["order"], -len(t.get("tasks", [])), t.get("variant", "")))
    for i, test in enumerate(tests, 1):
        test.pop("order")
        test["priority"] = i
        test.setdefault("tasks", [test["task"]])
        supporting = next((r for r in rows if r["task"] == test["task"]), None)
        if supporting:
            test["slot"] = supporting["slot"]
    return tests

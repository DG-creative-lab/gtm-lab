"""Retrospective UK shortlist replay. Prediction functions have no access to captures."""

import json
import re
from pathlib import Path

from . import intent
from .collection import tasks
from .feedback import destination
from .merchant_pages import HOUSE
from .query_plans import SEARCHES

PANEL = Path(__file__).resolve().parents[3] / "data/examples/uk-retrieval-panel.json"
CHANNEL = {"Machine maker": 0, "Direct": 1, "Retailer": 2}
# Each policy is the same for both questions. Price and stable ID always break ties.
POLICIES = {
    "price": ("Price only", ()),
    "maker": ("Machine maker first", ("maker",)),
    "preference": ("Home claim, then price", ("home",)),
    "direct": ("Home claim, then direct", ("home", "direct")),
    "source": ("Sales channel only", ("channel",)),
    "channel": ("Home claim, then sales channel", ("home", "channel")),
}
RULES = {
    "home": "Prefer documented home composting only when requested",
    "maker": "prefer the machine maker",
    "direct": "prefer brands selling directly over retailers",
    "channel": "machine maker, then other direct brands, then retailers",
}
# Identity keys are only for matching reviewed cards. Do not use them as ranking features.
NAMES = {
    "volluto": r"\bvolluto\b",
    "arpeggio": r"\barpeggio\b",
    "vienna": r"\bvienna lungo\b",
    "vaniglia": r"\bvaniglia\b",
    "cosmai": r"\bcosmai\b",
    "destination": r"\bdestination\b",
    "eden": r"\beden project\b",
    "grind": r"\bgrind (?:house|house blend) decaf\b",
    "illy": r"\billy\b",
    "lugat": r"\blugat\b",
    "torrie": r"\btorri[eé]\b",
}
LIMITS = (
    "This panel was assembled after seeing the answers. One observation per question can measure replay agreement only. "
    "The ranking rules, query rewrites and cutoffs are hypotheses. ChatGPT’s actual sources, searches and ranking process are unknown."
)


def blocked(offer):
    if offer["pack"] != 10:
        return "Wrong pack size"
    if offer["availability"] != "Listed":
        return offer["availability"] + " stock"
    if not offer["pence"] or not 0 < offer["pence"] < 600:
        return "No qualifying price"
    return ""


def rank(offers, rules, prefer_home, allow_grind=True):
    def key(offer):
        fields = {
            "home": prefer_home and not offer["home"],
            "maker": offer["channel"] != "Machine maker",
            "direct": offer["channel"] == "Retailer",
            "channel": CHANNEL[offer["channel"]],
        }
        return (*(fields[field] for field in rules), offer["pence"], offer["id"])

    pool = [o for o in offers if not blocked(o) and (allow_grind or o["id"] != "grind")]
    return [o["id"] for o in sorted(pool, key=key)]


def gate(row, depth):
    """Optional extra discovery requirement for Grind only. Other merchant ranks are unavailable."""
    if not row["position"] or row["position"] > depth:
        return "Outside cutoff"
    if row["sku"] != "PODTRIAL-D":
        return "No matching SKU"
    if (
        row["stock"] != "in_stock"
        or row["plan"] == "Required"
        or not row["price"]
        or not 0 < float(row["price"]) < 6
    ):
        return "Offer check failed"
    return "Included"


def predict(panel, evidence):
    offers = panel["offers"]
    runs = []
    for key, (name, rules) in POLICIES.items():
        method = " → ".join([*(RULES[r] for r in rules), "lower price", "product ID"])
        runs.append(
            {
                "id": key,
                "name": name,
                "method": method,
                "orders": {arm: rank(offers, rules, arm == "composting") for arm in SEARCHES},
            }
        )
    probes = []
    for pair in evidence["pairs"]:
        for depth in (3, 5, 10):
            reasons = {arm: gate(pair[arm], depth) for arm in SEARCHES}
            probes.append(
                {
                    "name": pair["name"],
                    "key": pair["key"],
                    "depth": depth,
                    "queries": {arm: pair[arm]["query"] for arm in SEARCHES},
                    "positions": {arm: pair[arm]["position"] for arm in SEARCHES},
                    "reasons": reasons,
                    "orders": {
                        arm: rank(
                            offers,
                            POLICIES["channel"][1],
                            arm == "composting",
                            reasons[arm] == "Included",
                        )
                        for arm in SEARCHES
                    },
                }
            )
    return runs, probes


def identify(line, offers):
    """A range URL alone does not identify a blend. Unknown cards remain in their positions."""
    if line["result"]["state"] in {"Conflict", "Ambiguous"}:
        return None
    link = destination(line)
    text = " ".join(line["quote"].casefold().split())
    if re.search(r"\bvertuo\b", text) or not re.search(r"\bdecaf(?:feinat(?:o|ed))?\b", text):
        return None
    if any(n != "10" for n in re.findall(r"\b(\d+)[ -]*(?:pods?|capsules?|pack)\b", text)):
        return None
    matches = [k for k, pattern in NAMES.items() if re.search(pattern, text)]
    if len(matches) != 1:
        return None
    key = matches[0]
    if link == offers[key]["url"] or (key == "grind" and link == HOUSE):
        return key
    return None


def observed(study, entries, panel):
    """Use one current reviewed organic card sequence per exact prompt. Never transmit quotes."""
    available = tasks(study)
    offers = {o["id"]: o for o in panel["offers"]}
    result = {}
    for arm, prompt in SEARCHES.items():
        rows = [
            r
            for r in entries
            if r.get("origin") == "exploration"
            and r.get("revision") == study.revision
            and r.get("surface") == "ChatGPT Search"
            and r.get("track") == "Exploratory"
            and r.get("prompt") == prompt
            and (task := available.get(r.get("task")))
            and task["prompt"] == prompt
            and task["surface"] == r["surface"]
            and task["track"] == r["track"]
        ]
        if len(rows) != 1:
            continue
        row = rows[0]
        lines = [m for m in row["matches"] if m["role"] == "Recommended"]
        ranks = [m["rank"] for m in lines]
        if len(lines) < 3 or set(ranks) != set(range(1, len(lines) + 1)):
            continue
        ordered = sorted(lines, key=lambda m: m["rank"])
        cards = [identify(m, offers) for m in ordered]
        known = [i for i in cards if i]
        if len(set(known)) != len(known):
            continue
        picks = [card for card, m in zip(cards, ordered, strict=True) if m["pick"]]
        result[arm] = {
            "cards": cards,
            "task": row["task"],
            "at": row["observed_at"],
            "pick": picks[0] if len(picks) == 1 else None,
            "absent": row["review"]["label"] == "absent" and "grind" not in cards,
        }
    return result


def score(orders, truth):
    if set(truth) != set(SEARCHES):
        return None
    exact = overlap = all_exact = total = picks = known_picks = 0
    for arm, record in truth.items():
        cards = record["cards"]
        simulated = orders[arm]
        exact += sum(a == b for a, b in zip(cards[:3], simulated[:3], strict=False))
        overlap += len(set(cards[:3]) & set(simulated[:3]))
        all_exact += sum(a == b for a, b in zip(cards, simulated, strict=False))
        total += len(cards)
        if record["pick"]:
            known_picks += 1
            picks += simulated[:1] == [record["pick"]]
    return {
        "exact": exact,
        "overlap": overlap,
        "all": all_exact,
        "total": total,
        "picks": picks,
        "known_picks": known_picks,
    }


def replay(panel, evidence, truth):
    runs, probes = predict(panel, evidence)
    for row in runs + probes:
        row["score"] = score(row["orders"], truth)
    complete = all(arm in truth for arm in SEARCHES)
    leaders = []
    if complete:
        best = max(r["score"]["exact"] for r in runs)
        leaders = [r["name"] for r in runs if r["score"]["exact"] == best]
        summary = f"{' / '.join(leaders)} matched {best} of 6 top-three positions."
        if len(leaders) > 1:
            summary += " Multiple rules tie."
        else:
            winner = next(r for r in runs if r["name"] == leaders[0])
            s = winner["score"]
            summary += (
                f" Across both complete lists it matched {s['all']} of {s['total']} positions."
            )
        unresolved = sum(card is None for pair in truth.values() for card in pair["cards"])
        if unresolved:
            summary += f" Unresolved cards counted as misses · {unresolved}."
    else:
        summary = "Comparison pending. Both exact ChatGPT Search questions need one reviewed answer with at least three consecutive organic ranks."
    runs.sort(key=lambda row: -(row["score"]["exact"] if row["score"] else 0))
    return {
        "summary": summary,
        "leaders": leaders,
        "truth": truth,
        "runs": runs,
        "probes": probes,
        "offers": {o["id"]: {**o, "excluded": blocked(o)} for o in panel["offers"]},
        "panel_date": panel["reviewed"],
        "source": evidence["origin"],
        "catalogue_at": evidence["pairs"][0]["original"]["at"],
        "limits": LIMITS,
        "prompts": SEARCHES,
    }


def overview(study, entries, evidence=None):
    if not study.merchant:
        return None
    panel = json.loads(PANEL.read_text())
    return replay(panel, evidence or intent.overview(study), observed(study, entries, panel))


def report(study, entries):
    data = overview(study, entries)
    title = "Assistant retrieval simulation"
    if not data:
        return {"title": title, "answer": "Select a UK Grind decaf pod project."}
    lines = [data["summary"]]
    if data["leaders"]:
        for run in data["runs"]:
            s = run["score"]
            lines.append(
                f"{run['name']} · {s['exact']}/6 exact · {s['overlap']}/6 in the top three · {s['all']}/{s['total']} across all displayed ranks."
            )
        for arm, r in data["truth"].items():
            lines.append(
                f"{arm.title()} · {r['at'][:10]} · "
                + " → ".join(data["offers"][k]["name"] if k else "Unresolved" for k in r["cards"])
            )
        for depth in (3, 5, 10):
            rows = [r for r in data["probes"] if r["depth"] == depth]
            values = ", ".join(f"{r['name']} {r['score']['exact']}/6" for r in rows)
            lines.append(
                f"Inspect first {depth} Grind results with the home-claim and channel rule · {values}."
            )
        lines.append(
            "Only Grind has a UCP cutoff in this sensitivity check. All other offers stay fixed."
        )
    lines.append(LIMITS)
    return {"title": title, "answer": "\n".join(lines), "simulation": data}

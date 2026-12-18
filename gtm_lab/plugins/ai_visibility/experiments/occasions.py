"""Exploratory analysis of matched occasions, separate from the frozen primary endpoint."""

import json
import re
from collections import Counter
from hashlib import sha256
from itertools import permutations

from gtm_lab.workspace.settings import DATA, SEED

from .. import competitors
from . import commercial, content

TITLE = "Shopper occasions and product attributes"
REPLAY = DATA / "pilots" / "grind-occasions.json"
REPLAY_SHA256 = "ac264338b71e6d163a82f6254424a69693b1c7673b2a3da2e35d9320eab96925"
CUES = {
    "Flavour": r"\b(?:flavou?r|chocolate|cacao|caramel|hazelnut|walnut|treacle|raisins?|cocoa|biscuity)\b",
    "Intensity": r"\b(?:intensity|stronger|strong|bold|dark roast)\b",
    "Decaf method": r"\b(?:swiss water|sugarcane|ethyl acetate|co2|solvent.free)\b",
    "Certification": r"\b(?:certifi\w*|t[üu]v)\b",
    "Buy once": r"\b(?:one[- ](?:off|time)|buy[- ]once|without (?:a )?subscription|standalone purchas\w*)\b",
}


def identity(product, match):
    if product["target"]:
        title = re.sub(r"https?://\S+", "", match["quote"]).casefold()
        names = re.findall(r"\b(house|dark)(?: blend)?[\s-]+decaf(?:feinated)?\b", title)
        if len(set(names)) == 1 and not product["flags"]:
            return "Grind " + names[0].title()
        return "Grind unresolved"
    if competitors.names_torrie(match):
        return "Torrié"
    if re.search(r"\brave\b", match["quote"] + " " + product["byline"], re.IGNORECASE) or re.match(
        r"https://(?:www\.)?ravecoffee\.co\.uk/", product["url"]
    ):
        return "Rave"
    return "Other"


def cues(text, pick, match):
    """Only count language attributed to the reviewed choice in its own paragraph."""
    text = re.sub(r"[ \t]*\n?\[Highlight (?:start|end)\]\n?", " ", text, flags=re.IGNORECASE)
    for paragraph in re.split(r"\n\s*\n", text):
        line = paragraph.strip()
        line = re.sub(r"(?i)(pick|choose|buy|pick is)\s*\n", r"\1 ", line)
        start = re.search(
            r"\b(?:i(?:['’]d| would) (?:choose|buy|pick)|my pick (?:is|would be))\s+",
            line,
            re.IGNORECASE,
        )
        if not start:
            continue
        phrase = re.split(
            r", though |, but |\bhowever\b|[.!?] (?:Choose|If |Alternatively|All three|The other)|\n",
            line[start.end() :],
            flags=re.IGNORECASE,
        )[0][:340]
        target = pick.split()[0]
        if target in ("Other", "No pick"):
            return []
        title = " ".join(match["quote"].splitlines()[0].split())
        if not (
            re.match(r"(?:the )?" + re.escape(title) + r"(?:\s|[,.]|$)", phrase, re.IGNORECASE)
            or re.match(r"(?:the )?" + re.escape(target) + r"\b", phrase, re.IGNORECASE)
        ):
            continue
        if any(
            b != target and re.search(r"\b" + b + r"\b", phrase, re.IGNORECASE)
            for b in ("Grind", "Torrié", "Rave")
        ):
            continue
        if re.search(
            r"\b(?:uncertain|unverified|no evidence|not certified|without certification)\b",
            phrase,
            re.IGNORECASE,
        ):
            continue
        return [name for name, pattern in CUES.items() if re.search(pattern, phrase, re.IGNORECASE)]
    return []


def observation(answer, row):
    lines = sorted(
        (m for m in row["matches"] if m["role"] == "Recommended"), key=lambda m: m["rank"] or 99
    )
    items = list(zip(answer["products"], lines, strict=True))
    if any(not p["rank"] for p, _ in items):
        raise ValueError(f"Review missing ranks in {answer['slot']} before comparing blends.")
    picks = [(p, m) for p, m in items if p["pick"]]
    if len(picks) > 1:
        raise ValueError("Review conflicting picks before comparing occasions.")
    pick = identity(*picks[0]) if picks else "No pick"
    first = next(((p, m) for p, m in items if p["target"] and p["rank"] <= 3), None)
    return {
        "slot": answer["slot"],
        "rank": first[0]["rank"] if first else None,
        "blend": identity(*first) if first else None,
        "pick": pick,
        "cues": cues(row["text"], pick, picks[0][1]) if picks else [],
        "flagged": any(p["flags"] for p, _ in items),
    }


def extract(study, entries):
    if not study.data.replication or study.data.replication.factor != "occasion":
        raise ValueError(
            "Open a completed neutral and after-dinner study. Keep the composting study separate."
        )
    comparison, protocol = commercial.paired(study, entries)
    neutral, dinner = protocol["questions"]
    if content.neutral(dinner) != neutral or "compost" not in neutral.casefold():
        raise ValueError(
            "Check that only the occasion changed and both questions retain composting."
        )
    indexed = study.indexed(entries)
    cells = {
        (a["surface"], a["repeat"], block["case"]): observation(a, indexed[a["slot"]])
        for block in comparison["blocks"]
        if block["fit"] == "Fits"
        for a in block["answers"]
    }
    rep = study.data.replication
    return {
        "evidence": protocol["evidence"],
        "total": protocol["reviewed"],
        "questions": [neutral, dinner],
        "platforms": {
            surface: [
                {
                    "round": n,
                    "neutral": cells[surface, n, rep.baseline],
                    "dinner": cells[surface, n, rep.variant],
                }
                for n in range(1, rep.rounds + 1)
            ]
            for surface in protocol["surfaces"]
        },
    }


def describe(surface, pairs):
    n = len(pairs)
    counts = []
    for arm in ("neutral", "dinner"):
        group = [p[arm] for p in pairs]
        counts.append(
            {
                "shortlist": sum(bool(r["rank"]) for r in group),
                "wins": sum(r["pick"].startswith("Grind ") for r in group),
                "picks": dict(Counter(r["pick"] for r in group)),
                "blends": dict(Counter(r["blend"] or "Absent" for r in group)),
            }
        )
    switches = Counter((p["neutral"]["blend"], p["dinner"]["blend"]) for p in pairs)
    shifts = [
        (count, a, b)
        for (a, b), count in switches.items()
        if a and b and a != b and "unresolved" not in (a + b)
    ]
    change = max(shifts, default=None)
    reasons = Counter(
        (p[arm]["pick"], cue)
        for p in pairs
        for arm in ("neutral", "dinner")
        for cue in p[arm]["cues"]
    )
    before, after = counts
    if change and change[0] > n / 2:
        count, a, b = change
        signal = f"The first Grind offer moved from {a} to {b} in {count}/{n} pairs."
        test = f"Test whether {b} leads after dinner on new days. Compare verified roast and intensity descriptions while holding the offer fixed."
    elif before["shortlist"] != after["shortlist"]:
        signal = f"Grind reached the top three in {before['shortlist']} → {after['shortlist']} of {n} answers."
        test = "Repeat the shortlist comparison with fixed prices and check the winner separately. Test one verified product detail at a time."
    elif before["wins"] == after["wins"] == n:
        signal = f"Grind won all {2 * n} choices."
        test = "Check whether each winning link opens the named blend before changing copy."
    else:
        signal = (
            f"Grind appeared in the top three in {before['shortlist']}/{n} answers in each group."
        )
        test = (
            "Collect fresh matched pairs before choosing a blend or editing a product description."
        )
    if not before["wins"] == after["wins"] == n:
        signal += f" Grind was picked in {before['wins']}/{n} neutral and {after['wins']}/{n} after-dinner answers."
        if before["picks"] == after["picks"] and len(before["picks"]) == 1:
            winner = next(iter(before["picks"]))
            if winner in {"Torrié", "Rave"}:
                signal += f" {winner} won all {2 * n} choices."
    return {
        "surface": surface,
        "pairs": pairs,
        "counts": counts,
        "signal": signal,
        "test": test,
        "language": [
            {"product": k[0], "cue": k[1], "hits": hits} for k, hits in sorted(reasons.items())
        ],
    }


def report(study, entries):
    if study.project == SEED.id and study.data.replication is None:
        try:
            raw = REPLAY.read_bytes()
            if sha256(raw).hexdigest() != REPLAY_SHA256:
                raise ValueError("Recorded evidence changed")
            data = json.loads(raw)
        except (OSError, ValueError):
            return {
                "title": TITLE,
                "answer": "The recorded occasion study is unavailable or has changed. Restore the reviewed evidence before using this report.",
            }
    else:
        try:
            data = extract(study, entries)
        except ValueError as error:
            return {"title": TITLE, "answer": str(error)}
    platforms = [describe(name, pairs) for name, pairs in data["platforms"].items()]
    neutral, dinner = data["questions"]
    prompts = {
        "Neutral": neutral,
        "Morning": dinner.replace(content.OCCASION, " for the morning"),
        "After dinner": dinner,
    }
    answer = f"{data['evidence']} · {data['total']} responses including controls. Neutral → after dinner. "
    answer += " ".join(p["surface"] + " · " + p["signal"] for p in platforms)
    answer += " These exploratory patterns cannot establish ranking causes. Morning is untested."
    return {
        "title": TITLE,
        "answer": answer,
        "occasions": {
            "evidence": data["evidence"],
            "platforms": platforms,
            "prompts": prompts,
            "orders": list(permutations(prompts)),
        },
    }

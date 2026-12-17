"""Build the competitor set before looking at outcomes. Score both panels on the same rows."""

from datetime import UTC, datetime
from itertools import combinations

from . import candidates, collection, holdout, retrieval, uk_scan, validation
from .discovery import LIMIT, Board, Page


def refresh(board):
    """Read two fixed public categories. An interrupted scan adds no leads."""
    pages = {page.url: page for page in board.pages}
    feeds = {}
    for label, index in candidates.INDEXES.items():
        try:
            feeds[label] = candidates.extract(index, uk_scan.fetch(index, category=True))
        except (OSError, ValueError) as exc:
            raise ValueError(f"{label} unavailable. No changes saved.") from exc
        if not feeds[label]:
            raise ValueError(f"No product links found in {label}. No changes saved.")
    known = {o["url"] for o in candidates.frozen()["offers"].values()}
    stamp = datetime.now(UTC).isoformat()
    for url, via in candidates.inventory(feeds).items():
        if url in known or url in pages or len(pages) >= LIMIT:
            continue
        pages[url] = Page(
            url=url,
            label=via[0],
            origin="Candidate category",
            via=candidates.INDEXES[via[0]],
            discovered=stamp,
        )
    if len(pages) == len(board.pages):
        raise ValueError("Both categories checked. No additional product links.")
    return Board(pages=list(pages.values()), indexes=board.indexes)


def shortlist(groups, budget=4):
    """Maximise distinct buying contexts covered within a fixed review budget."""
    products = sorted((p for group in groups.values() for p in group), key=lambda p: p["id"])
    channels = {p["id"]: kind for kind, group in groups.items() for p in group}

    def value(subset):
        contexts = {(channels[p["id"]], p["home"]) for p in subset}
        return (
            len(contexts),
            sum(len(p["scenarios"]) for p in subset),
            -sum(p["pence"] for p in subset),
        )

    options = combinations(products, min(budget, len(products)))
    return [p["name"] for p in max(options, key=value)]


def pool(study):
    if not study.merchant or not candidates.experiments().keys() <= collection.tasks(study).keys():
        return None
    old = validation.frozen()
    wave = candidates.frozen()
    snapshot = candidates.snapshot()
    if validation.digest(snapshot) != wave["sources"]:
        raise ValueError("Candidate review differs from the sealed panel.")
    extra = [
        page.url
        for page in study.board.pages
        if page.origin.startswith(("SerpApi", "Imported", "Candidate category"))
    ]
    result = candidates.discover(snapshot, old, extra)
    rejected = {
        page.url
        for page in study.board.pages
        if page.finding and page.finding.match == "Different product"
    }
    result["pending"] = [lead for lead in result["pending"] if lead["url"] not in rejected]
    offers = wave["offers"]
    # Retain both buyer needs and all channels. Prioritise alternatives that span rules.
    groups = {}
    for key, offer in offers.items():
        if retrieval.blocked(offer) or key == "grind":
            continue
        reason = [
            label
            for label, orders in wave["orders"]["expanded"].items()
            if any(key in order for order in orders.values())
        ]
        groups.setdefault(offer["channel"], []).append(
            {
                "id": key,
                "name": offer["name"],
                "url": offer["url"],
                "pence": offer["pence"],
                "home": offer["home"],
                "scenarios": reason,
            }
        )
    for group in groups.values():
        group.sort(key=lambda o: (-len(o["scenarios"]), o["pence"], o["id"]))
    for row in result["products"]:
        for field in ("pattern", "source_sha256"):
            row.pop(field)
    return {
        **result,
        "shortlist": shortlist(groups),
        "groups": groups,
        "sealed_at": wave["sealed_at"],
        "digest": wave["digest"],
    }


def evaluate(wave, base, answers):
    slots = len(answers) * 3
    comparison = {}
    for arm, panel in [("original", base), ("expanded", wave)]:
        ids = [m["id"] for _, lines in answers for m in validation.classify(lines, panel)]
        comparison[arm] = {
            "recognised": sum(bool(key) for key in ids),
            "eligible": sum(
                bool(key) and not retrieval.blocked(panel["offers"][key]) for key in ids
            ),
        }
    runs = candidates.score(wave, answers)
    primary = next(r for r in runs if r["id"] == wave["champion"])
    summary = (
        f"Recognised {comparison['original']['recognised']}/{slots} → {comparison['expanded']['recognised']}/{slots}. "
        f"Eligible {comparison['original']['eligible']}/{slots} → {comparison['expanded']['eligible']}/{slots}. "
        f"{primary['name']} · exact positions {primary['original']['exact']}/{slots} → {primary['expanded']['exact']}/{slots}."
    )
    return {**comparison, "runs": runs, "slots": slots, "summary": summary}


def trial(study, entries, source, wave, base):
    questions = []
    answers = []
    for q in source["questions"]:
        result = {k: q[k] for k in ("id", "label", "prompt", "home")}
        reviewed = holdout.reviewed(study, entries, source, q)
        if reviewed:
            result.update(at=reviewed["at"], slot=reviewed["slot"])
            row = next(r for r in entries if r["slot"] == reviewed["slot"])
            answers.append((q["home"], row["matches"]))
        questions.append(result)
    if len(answers) != len(questions):
        return {
            "questions": questions,
            "summary": f"{len(answers)}/{len(questions)} reviewed. Scores withheld until complete.",
        }
    for q, (home, lines) in zip(questions, answers, strict=True):
        q["observed"] = [card["id"] for card in validation.classify(lines, wave)]
        q["forecasts"] = {k: v["home" if home else "plain"] for k, v in wave["orders"].items()}
    return {"questions": questions, **evaluate(wave, base, answers)}


def overview(study, entries):
    data = pool(study)
    if not data:
        return None
    base = validation.frozen()
    wave = candidates.frozen()
    return {
        **data,
        "champion": wave["champion"],
        "names": {k: o["name"] for k, o in wave["offers"].items()},
        "replay": trial(study, entries, base, wave, base),
        "fresh": trial(study, entries, wave, wave, base),
    }


def report(study, entries=None):
    data = pool(study) if entries is None else overview(study, entries)
    title = "Candidate discovery" if entries is None else "Retrieval coverage"
    if not data:
        return {
            "title": title,
            "answer": "This comparison covers the UK Grind decaf ten-pack campaign with ChatGPT Search.",
        }
    rows = data["products"]
    active = [r["name"] for r in rows if not r["hold"]]
    held = [r["name"] + " · " + r["hold"] for r in rows if r["hold"]]
    answer = (
        f"Based on saved merchant and search links from {data['reviewed']}. "
        f"Four comparison offers · {', '.join(data['shortlist'])}. "
        f"Added to ranking · {', '.join(active) or 'none'}. Held for review · {', '.join(held) or 'none'}. "
        f"{len(data['pending'])} additional links need review. Checkout untested."
    )
    if entries is not None:
        answer += (
            "\nEarlier answers informed the additions. Replay only · "
            + data["replay"]["summary"]
            + "\nNew paired questions · "
            + data["fresh"]["summary"]
            + "\nThe same rule and tie breaks apply to both catalogues. One pair cannot establish general accuracy."
        )
    # Keep raw project leads and unreviewed URLs out of model context.
    return {
        "title": title,
        "answer": answer,
        "candidates": {**data, "pending": [], "pending_count": len(data["pending"])},
    }

"""Score only the current project's reviewed, post-freeze answers."""

from datetime import datetime

from . import candidates, validation
from .collection import tasks


def reviewed(study, entries, wave, q):
    rows = [r for r in entries if r.get("slot") == "field:" + q["id"]]
    if len(rows) != 1:
        return None
    row = rows[0]
    expected = {
        "task": q["id"],
        "origin": "validation",
        "track": validation.TRACK,
        "surface": validation.SURFACE,
        "revision": study.revision,
        "forecast": wave["digest"],
        "prompt": q["prompt"],
    }
    if any(row.get(k) != value for k, value in expected.items()):
        return None
    try:
        candidates.check_time(wave, datetime.fromisoformat(row["observed_at"]))
        actual = validation.classify(row["matches"], wave)
    except (ValueError, TypeError, KeyError):
        return None
    return {"slot": row["slot"], "at": row["observed_at"], "actual": actual}


def compare(key, strategy, questions):
    totals = {}
    presence = {"hit": 0, "false_alarm": 0, "miss": 0, "absent": 0}
    for q in questions:
        order = q["predictions"][key]
        for metric, count in validation.score(order, q["actual"]).items():
            totals[metric] = totals.get(metric, 0) + count
        target = any(card["id"] == "grind" for card in q["actual"])
        if "grind" in order:
            presence["hit" if target else "false_alarm"] += 1
        else:
            presence["miss" if target else "absent"] += 1
    return {"id": key, **strategy, **totals, "presence": presence}


def overview(study, entries):
    if not study.merchant:
        return None
    available = tasks(study)
    wave = validation.frozen()
    questions = []
    for question in wave["questions"]:
        if question["id"] not in available:
            return None
        q = {k: v for k, v in question.items() if k != "predictions"}
        q.update(reviewed(study, entries, wave, question) or {})
        questions.append(q)
    count = sum("actual" in q for q in questions)
    total = len(questions)
    result = {
        **{
            k: wave[k]
            for k in (
                "version",
                "digest",
                "sealed_at",
                "champion",
                "primary",
                "secondary",
                "protocol",
                "panel_date",
            )
        },
        "questions": questions,
        "runs": [],
        "summary": f"{count}/{total} answers reviewed. Scores and forecasts stay hidden until review is complete.",
        "limits": "Two pairs of UK questions in one browser. This tests paraphrases of one shopping task. It cannot establish general accuracy or explain ChatGPT’s ranking process.",
    }
    if count != total:
        return result
    for q, source in zip(questions, wave["questions"], strict=True):
        q["predictions"] = source["predictions"]
    runs = [compare(k, s, questions) for k, s in wave["strategies"].items()]
    runs.sort(key=lambda r: -r["exact"])
    champion = next(r for r in runs if r["id"] == wave["champion"])
    cards = [c for q in questions for c in q["actual"]]
    known = sum(bool(c["id"]) for c in cards)
    slots = total * 3
    result.update(
        runs=runs,
        slots=slots,
        known=known,
        unmatched=len(cards) - known,
        missing=slots - len(cards),
        offers=wave["offers"],
        summary=f"Preselected rule · {champion['name']} matched {champion['exact']}/{slots} positions. The frozen panel identified {known}/{slots} products.",
        leaders=[r["id"] for r in runs if r["exact"] == runs[0]["exact"]],
    )
    return result


def report(study, entries):
    data = overview(study, entries)
    title = "Simulation validation"
    if not data:
        return {
            "title": title,
            "answer": "This validation wave requires a UK Grind decaf ten-pack for an Original machine, under £6 before delivery, bought once, with ChatGPT Search.",
        }
    answer = data["summary"]
    if data["runs"]:
        r = next(row for row in data["runs"] if row["id"] == data["champion"])
        p = r["presence"]
        names = ", ".join(row["name"] for row in data["runs"] if row["id"] in data["leaders"])
        answer += (
            f" Highest exact score · {names} ({data['runs'][0]['exact']}/{data['slots']})."
            f" The preselected rule matched {r['first']}/{len(data['questions'])} first positions and {r['linked']}/{data['slots']} positions with a recognised destination."
            f" House Decaf in the top three · hits {p['hit']}, correct absences {p['absent']}, false positives {p['false_alarm']}, misses {p['miss']}."
            f" Predicting absence every time would give {p['absent'] + p['false_alarm']}/{len(data['questions'])} correct."
        )
        for q in data["questions"]:
            order = q["predictions"][r["id"]]
            forecast = f"#{order.index('grind') + 1}" if "grind" in order else "outside"
            actual = next(
                (f"#{i}" for i, c in enumerate(q["actual"], 1) if c["id"] == "grind"), "outside"
            )
            answer += f"\n{q['label']} · House Decaf forecast {forecast}, observed {actual}."
        answer += (
            "\nReview unmatched products before testing another frozen panel on new questions."
        )
    return {"title": title, "answer": answer + " " + data["limits"], "validation": data}

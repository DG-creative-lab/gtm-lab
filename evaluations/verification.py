"""Replay the live and alternative orders using one set of sealed UK retailer observations."""

import json
from datetime import datetime
from pathlib import Path

from evaluations.blind_score import ROOT, frozen
from gtm_lab.plugins.ai_visibility.retail.verification import DIGEST, Batch, Session, fresh

DATA = Path(__file__).with_name("followup.json")
OUTPUT = ROOT / "frontend/public/verification.json"
LOCK = "8df116c5d9e3839a2d012c19c46843007b3bb1c1fbd235a3b18e439a61080a7c"


def replay(run, mode):
    session = Session()
    if (
        run["baseline"] != DIGEST
        or run["status"] != "complete"
        or run["policy"] != "pods-v2"
        or not fresh(session.base, datetime.fromisoformat(run["started"]))
        or not 1 <= len(run["calls"]) <= 5
        or len(run["batches"]) != 3
        or set(run["pages"]) != {h for h in session.items if h.startswith("L")}
        or set(run["checks"]) != {h for h in session.items if h.startswith("C")}
    ):
        raise ValueError("Wrong study or incomplete evidence")
    saved = run["pages"] | run["checks"]
    batches = []
    for event in run["batches"]:
        if mode == "live":
            batch = Batch.model_validate(event)
        elif mode == "guided":
            batch = Batch.model_validate(session.suggest())
        elif mode == "catalogue":
            todo = session.pending()
            batch = Batch(
                listings=[h for h in todo if h.startswith("L")][:4],
                sources=[h for h in todo if h.startswith("C")][:2],
                objective="Use the original order within each queue.",
            )
        else:
            raise ValueError("Unknown strategy")
        session.apply(batch, saved=saved)
        report = session.report([])
        batches.append({**batch.model_dump(), "total": len(report["eligible"])})
    actual = session.report(run["selected"])
    expected = run["report"]
    if session.pending() or {**actual, "eligible": sorted(actual["eligible"])} != {
        **expected,
        "eligible": sorted(expected["eligible"]),
    }:
        raise ValueError("Mismatched outcomes")
    return batches


def dashboard():
    run = frozen(DATA, LOCK)
    orders = {mode: replay(run, mode) for mode in ("live", "catalogue", "guided")}
    session = Session()
    rows = {}
    for h, key in session.items.items():
        card = session.cards[key]
        check = run["checks"].get(h)
        page = session.base["pages"][key] if check else run["pages"][h]
        rows[h] = {
            "name": card["name"],
            "url": card["url"],
            "shop": key.partition(":")[0],
            "pence": page.get("pence"),
            "source": check,
            "eligible": h in run["report"]["eligible"],
            "selected": h in run["selected"],
            "reason": check["reason"]
            if check
            else " · ".join(page["issues"]) or "UK listing passed",
        }
    return {
        "orders": orders,
        "rows": rows,
        "before": session.base["coverage"]["verified"],
        "after": run["report"]["verified"],
        "calls": len(run["calls"]),
        "date": run["started"][:10],
        "inspected": run["report"]["inspected"],
        "held": run["report"]["confidence"]["held"],
        "sources": run["report"]["sources"],
    }


if __name__ == "__main__":
    report = dashboard()
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for name, batches in report["orders"].items():
        print(name, [(b["listings"], b["sources"], b["total"]) for b in batches])

"""Offline, fixed Grind experiment. Controls never enter agent context."""

import json
from pathlib import Path

from evaluations.blind_score import ROOT, frozen
from gtm_lab.plugins.ai_visibility.retail.cross_retail import (
    PodBrief,
    admission,
    confidence,
    estimate,
)

DATA = Path(__file__).parent
OUTPUT = ROOT / "frontend/public/cross-retail.json"


def score(run, reference):
    brief = PodBrief.model_validate_json((ROOT / "data/examples/grind-retail.json").read_text())
    pages = run["pages"]
    selected = run["selected"]
    if (
        run["policy"] != "pods-v1"
        or run["mode"] != "live"
        or run["status"] != "complete"
        or run["brief"] != brief.model_dump()
        or not 1 <= len(run["calls"]) <= 5
        or set().union(*run["inspections"]) != pages.keys()
        or admission(pages, selected) != run["admission"]
    ):
        raise ValueError("Mismatched study")
    report = estimate(brief, run["searches"], pages, selected)
    if report != run["coverage"]:
        raise ValueError("Coverage mismatch")
    seen = {c["id"] for s in run["searches"] for c in s["cards"]}
    states = {o["id"]: o["state"] for o in report["offers"]}
    positives = reference["positives"]
    controls = reference["controls"]

    def outcome(key):
        return states.get(key, "Screened out" if key in seen else "Not surfaced")

    admitted = {k for k, v in states.items() if v == "Verified"}
    return {
        **report,
        "confidence": confidence(report, pages),
        "date": run["started"][:10],
        "model": run["model"],
        "calls": len(run["calls"]),
        "attempts": len(pages),
        "seconds": run["seconds"],
        "reference": [{"name": name, "state": outcome(key)} for key, name in positives.items()],
        "found": len(positives.keys() & seen),
        "matched": len(admitted & positives.keys()),
        "controls_seen": len(controls.keys() & seen),
        "controls_admitted": len(controls.keys() & admitted),
        "unlabelled": len(admitted - positives.keys() - controls.keys()),
        "unsupported": len(set(selected) - admitted),
    }


def dashboard():
    run = frozen(
        DATA / "retail_run.json", "da97d4f45c564a07cf58ccd8b179fb7cde19d4ac5da7101625ff4a509261e5ad"
    )
    reference = frozen(
        DATA / "retail_reference.json",
        "7b1b9d1d720282fc7a01b05d2fc9537719e43526ab96321002bb05da18273088",
    )
    return score(run, reference)


if __name__ == "__main__":
    data = dashboard()
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(data["sources"], data["confidence"], data["reference"])

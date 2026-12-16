"""Compare annotated copy at each available evidence depth and propose a retest."""

from ..evaluators.fit import verdict


def compare_copy(study, case):
    cfg = study.data
    if not cfg.current:
        return {
            "title": "Wording test",
            "answer": "The brief needs the current copy, proposed copy and a review of which shoppers each version explicitly supports or excludes.",
        }
    rows = []
    for depth, label in enumerate(["Summary", *[e.label for e in cfg.evidence]]):
        rows.append(
            {
                "depth": label,
                "current": verdict(study, case, study.facts(depth, False)),
                "proposed": verdict(study, case, study.facts(depth, True)),
            }
        )
    first = rows[0]
    answer = f"For {cfg.profiles[case].label}, the current summary scores “{first['current']}” and the proposal scores “{first['proposed']}”."
    if any("Conflict" in (r["current"], r["proposed"]) for r in rows):
        answer += " Resolve the conflicting claims before recommending a change."
    elif len(rows) > 1 and rows[-1]["current"] == rows[-1]["proposed"]:
        answer += " With all supplied evidence the two versions give the same result."
    return {
        "title": "Would clearer wording help?",
        "answer": answer,
        "copy": [cfg.current.text, cfg.proposed.text],
        "rows": rows,
        "origin": "rules",
        "sources": study.knowledge["sources"],
    }


def plan_retest(study, stats):
    owner = study.data.owner
    answer = "Review the baseline first. If the wording changes, repeat the same questions under comparable conditions and track appropriate recommendations and exclusions separately."
    if not study.plan:
        answer = (
            "Define a buyer, a control case and the questions to repeat before testing a change."
        )
    return {
        "title": "Retest proposal",
        "answer": owner + " · " + answer,
        "baseline": stats["reviewed"],
        "owner": owner,
        "status": "Proposal only",
    }

"""Join masked grades with the corresponding saved answers. No model calls."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from .feedback import CASES, blind, specification


def answer_id(answer):
    return sha256(answer.encode()).hexdigest()[:16]


def candidates(rows):
    """Propose a narrow experiment only after repeated gains with no observed losses."""
    drafts = []
    for method in dict.fromkeys(r["method"] for r in rows):
        group = [r for r in rows if r["method"] == method]
        if any(
            not r["lesson"]["decision"]
            or not r["lesson"]["evidence"]
            or (r["baseline"]["rationale"] and not r["lesson"]["rationale"])
            for r in group
        ):
            continue
        gains = [r for r in group if r["lesson"]["rationale"] and not r["baseline"]["rationale"]]
        if len(gains) < 2:
            continue

        def total(arm, group=group):
            return sum(c["input"] for r in group for c in r[arm]["calls"])

        extra_skills = set.intersection(
            *(set(r["lesson"]["skills"]) - set(r["baseline"]["skills"]) for r in gains)
        )
        drafts.append(
            {
                "status": "proposal",
                "method": method,
                "examples": [r["title"] for r in gains],
                "inputDelta": total("lesson") - total("baseline"),
                "additionalSkills": sorted(extra_skills),
            }
        )
    return drafts


def summarise(report, grades):
    cases = report["cases"]
    digest = sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()
    if (
        digest != report["specHash"]
        or cases != specification()
        or len(report["pairs"]) != len(CASES)
        or report["synthetic"] is not True
    ):
        raise ValueError("Incomplete or changed evaluation")
    grouped = {False: [], True: []}
    seen = set()
    details = []
    for case, pair in zip(cases, report["pairs"], strict=True):
        if (
            len(pair) != 2
            or {r["enabled"] for r in pair} != {False, True}
            or pair[0]["revision"] != pair[1]["revision"]
        ):
            raise ValueError("Arms are missing or mismatched")
        comparison = {}
        for r in pair:
            on = r["enabled"]
            calls = r["calls"]
            decision = r["answer"].strip().split("\n", 1)[0].strip(" *#.`").upper()
            if (
                r["decision"] != (decision == case["expected"])
                or r["evidence"] != ("check_sources" in r["tools"])
                or not calls
                or r["status"] != "complete"
                or not r["answer"].strip()
                or r["reminders"] != ([case["lesson"]] if on else [])
                or any(
                    c["model"] != report["model"] or c["input"] is None or c["output"] is None
                    for c in calls
                )
            ):
                raise ValueError("Incomplete measurement or reminder mismatch")
            key = answer_id(r["answer"])
            if key in seen:
                raise ValueError("Duplicate response needs case-specific grading")
            seen.add(key)
            grade = grades[key]
            if type(grade["pass"]) is not bool:
                raise ValueError("Missing rationale grade")
            arm = "lesson" if on else "baseline"
            row = {**r, "rationale": grade["pass"], "note": grade["note"]}
            comparison[arm] = row
            grouped[on].append(row)
        entry = {**case, **comparison}
        entry["methodId"] = case["lesson"]
        details.append(entry)
    result = {}
    for on, rows in grouped.items():
        calls = [c for r in rows for c in r["calls"]]
        result["lesson" if on else "baseline"] = {
            "decisions": sum(r["decision"] for r in rows),
            "reasons": sum(r["rationale"] for r in rows),
            "grounded": sum(r["evidence"] for r in rows),
            "calls": len(calls),
            "first": sum(r["calls"][0]["input"] for r in rows),
            "input": sum(c["input"] for c in calls),
            "output": sum(c["output"] for c in calls),
            "cached": sum(c["cached"] for c in calls),
            "peak": max(c["input"] for c in calls),
        }
    return {k: report[k] for k in ("date", "suite", "model", "specHash", "synthetic")} | {
        "results": result,
        "candidates": candidates(details),
        "rows": details,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--grades", type=Path, help="Omit to create a masked review file.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    if args.grades:
        result = summarise(report, json.loads(args.grades.read_text()))
    else:
        result = blind(report)
    args.output.touch(exist_ok=False, mode=0o600)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")

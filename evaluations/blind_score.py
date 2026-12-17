"""Score a completed discovery record offline, never in the model process."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from evaluations import adaptive
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, admit
from gtm_lab.plugins.ai_visibility.retail.waitrose import (
    MAX_PAGES,
    MAX_RESULTS,
    MAX_SEARCHES,
    snapshot,
)

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "data/examples/blind-brief.json"
REFERENCE = ROOT / "evaluations/blind/reference.json"


def frozen(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Frozen evaluation input changed")
    return json.loads(raw)


def score(run):
    second = run["brief"].get("retailer") == "Sous Chef UK"
    salt = run["brief"].get("product") == "salt"
    if salt:
        if (run.get("strategy"), run.get("mode")) != ("selector-v1", "live") or run.get(
            "policy"
        ) not in {"v2", "v3"}:
            raise ValueError("Expected frozen live selector study")
        brief = frozen(
            BRIEF.with_name("blind-salt.json"),
            "eabd146c1b023d8d89332a97f3f335c41a8753ee1eafd09956055140ca266bbb",
        )
        gold = frozen(
            ROOT / "evaluations/strategy/reference.json",
            "e8e1faa8db29e26d1da9067f54d6895867c14e29f13678d97bf7c808d4abb2c0",
        )
    elif second:
        if run.get("mode") != "live" or run.get("policy") != "v2":
            raise ValueError("Expected live collection with updated verification")
        brief = frozen(
            BRIEF.with_name("blind-crisps.json"),
            "25d7633b88beac1fac40f1285fa0ea815bf905fd021c1bcda2fcbb7f9e34f6f2",
        )
        gold = frozen(
            REFERENCE.parent / "sous-chef/reference.json",
            "19d8e2d7f735517de51e2a1b9e83bee6b340ef10b440a3c7075145cd7b1e9a58",
        )
    else:
        brief = frozen(BRIEF, "2c1a946a4367c19dc189d7c5f55086026f0b5350c95be40db2c0026a9ccd112b")
        gold = frozen(REFERENCE, "e98d7d47be280253900c457c5e383ff82b7bd04270f75fdd58b0277e1420c552")
    if run["brief"] != brief or run["status"] != "complete":
        raise ValueError("Only completed runs on the frozen brief can be scored")
    if (
        not 1 <= len(run["calls"]) <= 5
        or len(run["inspections"]) + len(run["searches"]) > 5
        or any(len(event["ids"]) > MAX_RESULTS for event in run["searches"])
        or len(run["searches"]) > MAX_SEARCHES
        or len(run["pages"]) > MAX_PAGES
    ):
        raise ValueError("Discovery exceeded the budget")
    if run.get("strategy") in ("adaptive", "selector-v1") or "coverage" in run:
        adaptive.validate(run)
    if run.get("mode") == "saved-search":
        term, digest, hits = snapshot(
            frozen(
                REFERENCE.with_name("search.json"),
                "a11378a5f256127ce66c47df97d140cde03d83197d57bd9ea64df175613be498",
            )
        )
        for event in run["searches"]:
            if event["ids"] and (
                event["query"].casefold() != term.casefold()
                or event.get("digest") != digest
                or event["ids"] != list(hits)
            ):
                raise ValueError("Search differs from archived evidence")
    reference = {r["id"]: r for r in gold["rows"]}
    positives = {k for k, v in reference.items() if not v["exclude"]}
    found = {k for event in run["searches"] for k in event["ids"]}
    attempted = set(run["pages"])
    if not attempted <= found or attempted != {i for batch in run["inspections"] for i in batch}:
        raise ValueError("Inspections must come from the recorded searches")
    for sku, page in run["pages"].items():
        if sku != page["id"] or (sku in reference and page["url"] != reference[sku]["url"]):
            raise ValueError("Mismatched listing identity")
        if (
            second
            and page.get("digest")
            and sku in reference
            and reference[sku].get("offer", page["url"]) != page.get("offer")
        ):
            raise ValueError("Wrong offer variant")
    inspected = {k for k, v in run["pages"].items() if v.get("digest")}
    if not inspected or any(
        not page.get("digest") and not page["issues"] for page in run["pages"].values()
    ):
        raise ValueError("Missing product evidence")
    proposed = set(run["selected"])
    checked = admit(
        Brief.model_validate(brief), proposed, run["pages"], policy=run.get("policy", "v1")
    )
    if checked != run["admission"]:
        raise ValueError("Stored decision differs from the evidence checks")
    admitted = {k for k, v in checked.items() if not v}

    def metrics(ids):
        hits = len(positives & ids)
        judged = len(ids & reference.keys())
        return {
            "hits": hits,
            "total": len(ids),
            "judged": judged,
            "precision": hits / judged if judged else None,
            "lower_bound": hits / len(ids) if ids else None,
            "recall": hits / len(positives),
            "false_positives": sorted((ids & reference.keys()) - positives),
            "missed": sorted(positives - ids),
            "unknown": sorted(ids - reference.keys()),
        }

    stages = {"found": found, "inspected": inspected, "proposed": proposed, "admitted": admitted}
    return {
        "reference": gold["category"],
        "reviewed": gold["reviewed"],
        "eligible": len(positives),
        "metrics": {key: metrics(ids) for key, ids in stages.items()},
        "unsupported": sorted(proposed - inspected),
        "failed_reads": sorted(attempted - inspected),
        "rows": [{**row, **{k: row["id"] in v for k, v in stages.items()}} for row in gold["rows"]],
        "usage": {
            key: sum(call[key] for call in run["calls"])
            if run["calls"] and all(call.get(key) is not None for call in run["calls"])
            else None
            for key in ("input", "cached", "output")
        },
    }


def dashboard():
    live, diagnostic = (
        json.loads(REFERENCE.with_name(f"{name}.json").read_text())
        for name in ("live", "diagnostic")
    )
    result = score(diagnostic)
    if (
        live["status"] != "incomplete"
        or live["brief"] != diagnostic["brief"]
        or live["skill"] != diagnostic["skill"]
    ):
        raise ValueError("Expected the original live failure and a matched diagnostic")

    def study_rows(result):
        return [
            {
                k: row[k]
                for k in (
                    "id",
                    "name",
                    "category_pence",
                    "exclude",
                    "found",
                    "inspected",
                    "proposed",
                    "admitted",
                )
            }
            | {"url": row.get("offer", row["url"])}
            for row in result["rows"]
        ]

    def summary(run):
        return {
            "calls": len(run["calls"]),
            "seconds": run["seconds"],
            "queries": [
                {"term": s["query"], "count": len(s["ids"]), "error": s.get("error")}
                for s in run["searches"]
            ],
            "inspected": len(run["pages"]),
            "selected": len(run["selected"]),
            "tokens": {
                key: sum(c[key] for c in run["calls"]) for key in ("input", "output", "cached")
            },
        }

    second_run = frozen(
        REFERENCE.parent / "sous-chef/live.json",
        "0e7cd01deae7e0502082b7f55b155c904482bfe17117a840223301ccfefbc64e",
    )
    experiment = json.loads((REFERENCE.parent / "sous-chef/adaptive.json").read_text())
    second = score(second_run)
    replay = admit(
        Brief.model_validate(diagnostic["brief"]), diagnostic["selected"], diagnostic["pages"]
    )
    smoke = json.loads(REFERENCE.with_name("waitrose-check.json").read_text())
    new = {
        "model": second_run["model"],
        "reviewed": second["reviewed"],
        "eligible": second["eligible"],
        "reference": second["reference"],
        "rows": study_rows(second),
        "live": summary(second_run),
        "totals": {stage: m["hits"] for stage, m in second["metrics"].items()},
        "precision": second["metrics"]["admitted"]["precision"],
        "recall": second["metrics"]["admitted"]["recall"],
        "distinct": second["metrics"]["found"]["total"],
    }
    seen = set()
    eligible = {row["id"] for row in second["rows"] if not row["exclude"]}
    for query, event in zip(new["live"]["queries"], second_run["searches"], strict=True):
        added = set(event["ids"]) - seen
        query.update(added=len(added), eligible=len(added & eligible))
        seen.update(added)
    return {
        "adaptive": adaptive.compare(second_run, experiment, second, score(experiment)),
        "second": new,
        "replay": sum(not issues for issues in replay.values()),
        "checks": [len(s["ids"]) for s in smoke["searches"]],
        "model": diagnostic["model"],
        "live": summary(live),
        "diagnostic": summary(diagnostic),
        "reviewed": result["reviewed"],
        "reference": result["reference"],
        "eligible": result["eligible"],
        "rows": study_rows(result),
        "totals": {stage: m["hits"] for stage, m in result["metrics"].items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, nargs="?", help="Omit for the demo dashboard")
    args = parser.parse_args()
    result = score(json.loads(args.record.read_text())) if args.record else dashboard()
    print(json.dumps(result, indent=2, ensure_ascii=False))

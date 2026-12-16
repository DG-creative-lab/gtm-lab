"""Count only reviewed responses matched to a planned observation."""

from collections import Counter

from ..domain.study import Study


def coverage(study: Study, entries):
    indexed = study.indexed(entries)
    rows = []
    for surface in sorted({s["surface"] for s in study.plan.values()}):
        for case, profile in study.data.profiles.items():
            keys = [
                k for k, v in study.plan.items() if v["surface"] == surface and v["case"] == case
            ]
            if not keys:
                continue
            counts = Counter(indexed[k]["review"]["label"] for k in keys if k in indexed)
            rows.append(
                {
                    "surface": surface,
                    "case": case,
                    "shopper": profile.label,
                    "planned": len(keys),
                    "reviewed": sum(counts.values()),
                    "labels": dict(counts),
                    "slots": keys,
                }
            )
    return {"rows": rows, "planned": len(study.plan), "reviewed": len(indexed)}

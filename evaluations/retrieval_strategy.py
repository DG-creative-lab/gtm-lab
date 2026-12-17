"""Offline equal-step retrieval comparisons and separately scored live decisions."""

import json
from pathlib import Path

from evaluations.blind_score import frozen, score
from gtm_lab.plugins.ai_visibility.retail.adaptive import CARD_LIMIT
from gtm_lab.plugins.ai_visibility.retail.agent import Brief, admit
from gtm_lab.plugins.ai_visibility.retail.selection import choose
from gtm_lab.plugins.ai_visibility.retail.souschef import pack

DATA = Path(__file__).parent / "strategy"
CRISPS = DATA.parent / "blind/sous-chef"


def study(run, continuation, extra):
    brief = Brief.model_validate(run["brief"])
    first, second, third = run["searches"]
    if (
        continuation["source"] != second["source"]
        or continuation["ids"][:CARD_LIMIT] != second["ids"]
        or len(continuation["ids"]) != 2 * CARD_LIMIT
    ):
        raise ValueError("Unmatched archived category prefix")
    moves = [choose(brief, run["searches"][:i]) for i in range(3)]
    if [m.query for m in moves[:2]] != [first["query"], second["query"]]:
        raise ValueError("Cannot replay an unobserved prefix")
    alternatives = {"continue": continuation["ids"][CARD_LIMIT:]}
    for event in [third, extra]:
        if event is None:
            continue
        if (
            event["source"] == "/search"
            and event["term"] == f"{brief.product.split()[-1]} {brief.grams}g"
        ):
            alternatives["refine"] = event["ids"]
        elif event["source"] == second["source"] and event["page"] == second["page"] + 1:
            alternatives["page"] = event["ids"]
        else:
            raise ValueError("Third batch is not a comparable alternative")
    chosen = moves[-1].action
    if chosen not in alternatives or any(
        len(ids) != CARD_LIMIT or len(set(ids)) != CARD_LIMIT for ids in alternatives.values()
    ):
        raise ValueError("Unavailable or unmatched retrieval budget")
    # Join labels only once the selector and alternative batches are fixed.
    scored = score(run)
    labels = {row["id"]: row for row in scored["rows"] if not row["exclude"]}
    eligible = set(labels)
    seen = set()
    steps = []
    batches = [first["ids"], second["ids"], alternatives[chosen]]
    for move, batch in zip(moves, batches, strict=True):
        new = set(batch) - seen
        steps.append(
            {
                "action": move.action,
                "reason": move.reason,
                "added": len(new),
                "overlap": len(batch) - len(new),
                "gains": len(new & eligible),
            }
        )
        seen.update(batch)
    prefix = set(first["ids"] + second["ids"])
    comparison = []
    for action, ids in alternatives.items():
        retrieved = prefix | set(ids)
        comparison.append(
            {
                "action": action,
                "distinct": len(retrieved),
                "hits": len(retrieved & eligible),
                "misses": [labels[i]["name"] for i in sorted(eligible - retrieved)],
            }
        )
    return {
        "product": brief.product,
        "eligible": len(eligible),
        "reference": scored["reference"],
        "selected": chosen,
        "steps": steps,
        "comparison": comparison,
        "original": scored["metrics"]["found"]["hits"],
        "observed": run.get("strategy") == "selector-v1",
    }


def dashboard():
    old = frozen(
        CRISPS / "adaptive.json", "1b8fd1f61dc23de9713d168846a1857e58e7be238c01d3e34c8a0bf6b77e3f6a"
    )
    baseline = frozen(
        CRISPS / "live.json", "0e7cd01deae7e0502082b7f55b155c904482bfe17117a840223301ccfefbc64e"
    )
    salt = frozen(
        DATA / "live.json", "5bc9e83c9a2e55f07fa05881baf6273b24df6bd30acce04709af483adc526c53"
    )
    extra = baseline["searches"][2]
    replay = study(
        old,
        frozen(
            DATA / "continuation.json",
            "508f8104e9d9f4726ff4b53e4ce914c8df02bbf968b9e55de4cf4aeb1f941478",
        ),
        extra | {"source": "/search", "term": extra["query"]},
    )
    fresh = study(
        salt,
        frozen(
            DATA / "salt-continuation.json",
            "1ba6693a935a52244d0ffef2148bebd0b51cec4108db07c0d04a409663463e26",
        ),
        None,
    )
    report = score(salt)
    admitted = report["metrics"]["admitted"]
    brief = Brief.model_validate(salt["brief"])
    checks = admit(brief, salt["pages"], salt["pages"], policy="v3")
    rows = [
        {
            "id": r["id"],
            "name": r["offer_name"],
            "url": r["offer"],
            "pence": r["price_pence"],
            "step": next(
                (i for i, e in enumerate(salt["searches"], 1) if r["id"] in e["ids"]), None
            ),
            "accepted": r["admitted"],
        }
        for r in report["rows"]
        if not r["exclude"]
    ]
    return {
        "live": fresh,
        "replay": replay,
        "rows": rows,
        "model": salt["model"],
        "date": report["reviewed"],
        "calls": len(salt["calls"]),
        "usage": report["usage"],
        "seconds": salt["seconds"],
        "inspected": len(salt["pages"]),
        "admitted": admitted,
        "unsupported": report["unsupported"],
        "unknown": report["metrics"]["inspected"]["unknown"],
        "failed": report["failed_reads"],
        "recheck": {
            "held": [sku for sku in salt["coverage"]["supported"] if checks[sku]],
            "normalised": [
                sku
                for sku, page in salt["pages"].items()
                if not page["size"] and pack(page["name"])
            ],
        },
    }


if __name__ == "__main__":
    print(json.dumps(dashboard(), indent=2, ensure_ascii=False))

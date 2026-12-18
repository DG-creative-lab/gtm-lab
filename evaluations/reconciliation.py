"""Compare sealed agent outputs and deterministic decisions to separately frozen labels."""

import json
from hashlib import sha256

from evaluations.blind_score import ROOT, frozen
from gtm_lab.plugins.ai_visibility.retail.public_product import host
from gtm_lab.plugins.ai_visibility.retail.reconciliation import Evidence
from gtm_lab.plugins.ai_visibility.retail.reconciliation_agent import SKILL, Proposal
from gtm_lab.plugins.ai_visibility.retail.reconciliation_study import CASES, snapshot

REFERENCE = "12dd7aa0d9263a6e592571543a7ac2d943b6c31e6f3d93724fd2112958c327cc"
TRACE = "881253c830010550e3299927506c2fa82a37ab4f1c6c3f04d15d594953ded6d8"
DEST = ROOT / "frontend/public/reconciliation.json"
FIELDS = ["action", "price", "home", "machine_sources", "peers"]


def load_run():
    return frozen(ROOT / "evaluations/reconciliation_run.json", TRACE)


def score(run):
    expected = frozen(ROOT / "evaluations/reconciliation-reference.json", REFERENCE)
    if (
        run["status"] != "complete"
        or run["reads"] != CASES
        or run["skill"] != sha256(SKILL.read_bytes()).hexdigest()
        or not 2 <= len(run["calls"]) <= 3
        or set(expected) != set(CASES)
    ):
        raise ValueError("Incomplete or different study")
    proposals = [Proposal.model_validate(p, strict=True) for p in run["proposals"]]
    if sorted(p.id for p in proposals) != sorted(CASES):
        raise ValueError("Require one proposal for every tested listing")
    results = {}
    for p in proposals:
        actual = p.model_dump()
        errors = []
        for field, answer in zip(FIELDS, expected[p.id], strict=True):
            observed = actual[field]
            if (sorted(observed) if isinstance(observed, list) else observed) != answer:
                errors.append(field)
        results[p.id] = {"proposal": actual, "errors": errors}
    return results


def dashboard():
    run = load_run()
    scores = score(run)
    evidence, _ = snapshot()
    listings = list(evidence.listings.values())
    expected = frozen(ROOT / "evaluations/reconciliation-reference.json", REFERENCE)
    refs = {
        r.key: {
            "source": r.source,
            "publisher": r.publisher,
            "reason": r.reason,
            "support": r.support,
            "claim": r.claim,
            "gtin": r.gtin,
        }
        for r in evidence.references.values()
    }
    standalone = Evidence(listings, [], evidence.at)
    independent = [p for p in listings if host(p.url) != "maxicoffee.com"]
    remaining = Evidence(
        independent,
        [r for r in evidence.references.values() if r.target in {p.key for p in independent}],
        evidence.at,
    )
    rows = []
    for row in evidence.decisions():
        key = row["id"]
        item = evidence.listings[key]
        if (
            key in expected
            and [row["action"], row["price"], row["home"], row["machineSources"], row["peers"]]
            != expected[key]
        ):
            raise ValueError("Rules differ from the frozen expectation")
        rows.append(
            {
                **row,
                "name": item.name,
                "seller": host(item.url),
                "url": item.url,
                "gtin": item.gtin,
                "stock": item.stock,
                "packs": list(item.packs),
                "agent": scores.get(key),
                "alone": standalone.reconcile(key),
                "withoutMaxi": remaining.reconcile(key) if key in remaining.listings else None,
            }
        )
    return {
        "date": evidence.at.date().isoformat(),
        "requests": len(run["calls"]),
        "model": run["model"],
        "tested": len(scores),
        "passed": sum(not p["errors"] for p in scores.values()),
        "fields": {
            field: sum(field not in p["errors"] for p in scores.values()) for field in FIELDS
        },
        "references": refs,
        "rows": rows,
    }


if __name__ == "__main__":
    results = dashboard()
    DEST.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print(results["passed"], results["fields"])

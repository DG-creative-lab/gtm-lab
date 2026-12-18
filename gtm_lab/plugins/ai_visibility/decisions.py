"""Local, append-only review of a versioned UK staging brief."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field

from gtm_lab.contracts import Name, Text, Value

from .competitors import intelligence
from .experiments import interventions
from .merchant_pages import HOUSE, TASTER

SCOPE = "Approval covers isolated staging only. No live feed, website, assistant or budget change is authorised."
SCHEDULE = [
    {
        "id": f"{n + 1}-{i + 1}",
        "saved": saved,
        "first": "Control" if (n + i) % 2 == 0 else "Proposal",
    }
    for n in range(2)
    for i, saved in enumerate(("None", "House", "House Decaf"))
]
PROTOCOL = {
    "schedule": SCHEDULE,
    "setup": "Use a merchant-approved staging copy. Hold price, pack, availability and page copy outside the proposed edits fixed. Use separate sessions with the same saved preference for each arm. Follow the assigned order.",
    "metric": "For each arm, count a pass only if the recommendation uniquely identifies the Decaf ten-pack, House Decaf is selected before interaction and the HTML buy target and offer agree on PODTRIAL-D. No basket actions.",
    "guard": "For each pair also check the regular House link on the proposed build. Mark a failure if it selects another blend. Record missing or uncertain checks as Unknown.",
    "decision": "Stop on a new mismatch, any failed proposal or failed regular House check. Any remaining unknown makes the comparison inconclusive. Require six proposal passes and improvement over control to advance to review.",
    "rollback": "Revert the staging patch and restore the shared-link fixture if a safeguard fails. Preserve the trace and investigate each failing state.",
    "followup": "Before a separate live decision, verify the submitted URL, one-off terms, permission and ingestion. Freeze a sample size, minimum useful effect and held-out shopper prompts. Compare exact destinations per eligible answer including absences against an unchanged blend. Track unsuitable recommendations separately.",
}
Status = Literal["Pass", "Fail", "Unknown"]


class Pair(Value):
    id: str
    control: Status
    proposal: Status
    regular: Status


class Request(Value):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


class Approve(Request):
    action: Literal["approve"]
    option: Name
    reviewer: Name
    owner: Name
    reason: Text
    scope: Literal["staging"]


class Defer(Request):
    action: Literal["defer"]
    option: Name
    reason: Text


class Hold(Request):
    action: Literal["stop", "reopen"]
    reason: Text


class Start(Request):
    action: Literal["start"]
    reference: Name


class Measure(Request):
    action: Literal["measure"]
    reference: Name
    pairs: list[Pair] = Field(min_length=6, max_length=6)


Action = Annotated[Approve | Defer | Hold | Start | Measure, Field(discriminator="action")]


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def evaluate(pairs):
    if [p.id for p in pairs] != [s["id"] for s in SCHEDULE]:
        raise ValueError("Record each assigned pair once in schedule order.")
    control = sum(p.control == "Pass" for p in pairs)
    proposed = sum(p.proposal == "Pass" for p in pairs)
    unknown = sum("Unknown" in (p.control, p.proposal, p.regular) for p in pairs)
    harms = sum(p.control == "Pass" and p.proposal == "Fail" for p in pairs)
    if any("Fail" in (p.proposal, p.regular) for p in pairs):
        verdict = "Stop and roll back"
    elif unknown:
        verdict = "Inconclusive"
    elif proposed > control:
        verdict = "Advance to separate review"
    else:
        verdict = "No improvement"
    return {
        "origin": "Operator-reported staging",
        "control": control,
        "proposal": proposed,
        "unknown": unknown,
        "regressions": harms,
        "verdict": verdict,
    }


def brief(study, comparison, impact):
    if not impact or impact.get("error"):
        return None
    by_id = {o["id"]: o for o in impact["options"]}
    options = []
    for key in impact["order"]["all"]:
        o = by_id[key]
        # This measurement protocol is for a destination change on an existing card.
        if "url" not in o["changes"] or "fallback" in o["changes"]:
            continue
        options.append(
            {
                "id": key,
                "steps": [impact["changes"][c] for c in o["changes"]],
                "effort": o["effort"],
                "predicted": o["counts"]["all"],
                "stripped": o["counts"]["stripped"]["aligned"],
                "strict": o["counts"]["strict"]["aligned"],
            }
        )
    if not options:
        return None
    landing = next(
        (
            t
            for t in comparison["tests"]
            if t.get("control") == TASTER and t.get("variant") == HOUSE
        ),
        None,
    )
    answers = [
        {k: r[k] for k in ("task", "date", "surface", "label", "grind", "grind_url")}
        for r in comparison["observations"]
        if landing and r["task"] in landing["tasks"] and r["grind_url"] == TASTER
    ]
    return {
        "title": "Grind House Decaf · UK ten-pack",
        "objective": "Check whether a Decaf recommendation opens the correct blend without breaking regular House.",
        "scope": SCOPE,
        "options": options,
        "protocol": PROTOCOL,
        "baseline": by_id["baseline"]["counts"]["all"],
        "evidence": {
            "answers": answers,
            "source": impact["source"],
            "panel": impact["panel"],
            "storefront": impact["storefront"],
            "feed": impact["feed"],
            "landing": impact["landing"],
            "limits": impact["limits"],
            "terms": sorted({q["plan"] for q in impact["queries"]}),
            "pages": study.merchant["checked"][:10],
            "origin": study.merchant["origin"],
        },
    }


def overview(study, entries, comparison=None, impact=None):
    if not study.merchant:
        return None
    if impact is None:
        impact = interventions.overview(study)
    current = brief(study, comparison or intelligence(study, entries), impact)
    history = study.decisions
    latest = history[-1] if history else None
    stamp = digest(
        {
            "version": "campaign-decision-v1",
            "campaign": study.revision,
            "project": study.project,
            "board": study.board.stamp,
            "merchant": study.merchant,
            "captures": sorted(digest(r) for r in entries),
            "brief": current,
        }
    )
    status = latest["status"] if latest else "Draft"
    if latest and latest["basis"] != stamp and status != "Draft":
        status = "Review again"
    if not current and status == "Draft":
        status = "Unavailable"
    return {
        "status": status,
        "basis": stamp,
        "revision": digest([stamp, len(history), latest]),
        "brief": current,
        "history": history,
        "project": study.project,
        "campaign": study.revision,
    }


def record(data, request):
    status = data["status"]
    action = request.action
    if request.revision != data["revision"]:
        raise ValueError("The plan changed. Reload before saving.")
    allowed = {
        "Draft": {"approve", "defer"},
        "Approved": {"start", "stop"},
        "In staging": {"measure", "stop"},
        "Review again": {"reopen"},
        "Deferred": {"reopen"},
        "Stopped": {"reopen"},
        "Measured": {"reopen"},
    }
    if (
        status == "Review again"
        and data["history"]
        and data["history"][-1]["status"] in {"Approved", "In staging"}
    ):
        allowed["Review again"].add("stop")
        if data["history"][-1]["status"] == "In staging":
            allowed["Review again"].discard("reopen")
    if action not in allowed.get(status, set()):
        raise ValueError("This action is unavailable at the current review stage.")
    event = {
        **request.model_dump(mode="json", exclude={"revision"}),
        "basis": data["basis"],
        "at": datetime.now(UTC).isoformat(),
        "status": {
            "approve": "Approved",
            "defer": "Deferred",
            "stop": "Stopped",
            "start": "In staging",
            "measure": "Measured",
            "reopen": "Draft",
        }[action],
    }
    if action in {"approve", "defer"}:
        if request.option not in {o["id"] for o in data["brief"]["options"]}:
            raise ValueError("Choose an eligible staging proposal.")
        event["snapshot"] = data["brief"]
    if action == "measure":
        event["result"] = evaluate(request.pairs)
    return event


def report(study, entries):
    data = overview(study, entries)
    title = "Campaign decision"
    if not data:
        return {"title": title, "answer": "Select a UK Grind decaf pod campaign."}
    status = data["status"]
    lines = [f"Campaign status · {status}. {SCOPE}"]
    plan = data["brief"]
    if not plan:
        lines.append("No eligible landing proposal. Recheck the evidence in Intervention impact.")
    elif status == "Review again":
        lines.append(
            "Evidence changed. Reopen the decision and review the new brief before staging."
        )
    else:
        key = None
        if status in {"Approved", "In staging", "Measured", "Stopped", "Deferred"}:
            key = next(
                e["option"]
                for e in reversed(data["history"])
                if e["action"] in {"approve", "defer"}
            )
        option = next((o for o in plan["options"] if o["id"] == key), plan["options"][0])
        counts = option["predicted"]
        evidence = plan["evidence"]
        lines.extend(
            [
                plan["objective"],
                f"Simulation · {counts['aligned']} of {counts['total']} cases aligned, {counts['unsafe']} remaining mismatches. With the selector dropped, {option['stripped']} cases aligned.",
                f"Reviewed project answers supporting the shared destination · {len(evidence['answers'])}.",
                evidence["feed"],
                evidence["landing"],
            ]
        )
        lines.extend(f"{s['owner']} · {s['action']} {s['test']}" for s in option["steps"])
        if status == "Measured":
            r = data["history"][-1]["result"]
            lines.append(
                f"Operator-reported staging · control {r['control']}/6, proposal {r['proposal']}/6, {r['unknown']} pairs with unknowns. {r['verdict']}."
            )
            lines.append(
                PROTOCOL["rollback"]
                if r["verdict"] == "Stop and roll back"
                else PROTOCOL["followup"]
                if r["verdict"] == "Advance to separate review"
                else "Review the unresolved result before planning another test."
            )
        elif status == "In staging":
            lines.extend(
                [PROTOCOL["setup"], PROTOCOL["metric"], PROTOCOL["guard"], PROTOCOL["decision"]]
            )
        else:
            lines.append(
                {
                    "Draft": "An operator must review the staging brief in Campaign decision.",
                    "Deferred": "Paused. Reopen for a new human decision.",
                    "Stopped": "Staging stopped. Review the history before reopening.",
                    "Approved": "Record a staging build reference before measuring six pairs.",
                }[status]
            )
    return {
        "title": title,
        "answer": "\n".join(lines),
        "stage": status,
        "revision": data["revision"],
        "support": [r["task"] for r in plan["evidence"]["answers"]] if plan else [],
        "next_action": lines[-1],
    }

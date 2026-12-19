"""Counterbalanced repetitions of frozen shopper questions. No collection or model calls."""

from collections import defaultdict
from datetime import UTC, datetime
from math import ceil, comb, floor, sqrt
from typing import Literal

from pydantic import Field, StrictBool

from gtm_lab.campaigns.brief import Campaign, Replication, Slot
from gtm_lab.contracts import Value

from .discovery import supported
from .planning import QUEUE
from .recommendations import compare


class Request(Value):
    revision: str
    rounds: int = Field(ge=2, le=12, multiple_of=2, strict=True)
    session: Literal["signed in", "signed out"]
    approved: StrictBool


def _design(study):
    prompts = {}
    surfaces = []
    cells = set()
    for slot in study.plan.values():
        case, surface = slot["case"], slot["surface"]
        if surface not in QUEUE:
            continue
        if surface not in surfaces:
            surfaces.append(surface)
        cells.add((case, surface))
        if prompts.setdefault(case, slot["prompt"]) != slot["prompt"]:
            raise ValueError("Align each shopper's wording across platforms and repeats first.")
    if len(surfaces) < 2 or len(cells) != len(prompts) * len(surfaces):
        raise ValueError("Plan the same shoppers on at least two consumer platforms.")
    profiles = study.data.profiles
    fits = [c for c in prompts if profiles[c].expected == "Fits"]
    controls = [c for c in prompts if c not in fits]
    if len(fits) != 2 or len({prompts[c] for c in fits}) != 2:
        raise ValueError("Select two suitable shoppers with distinct questions to compare.")
    if study.data.replication:
        protocol = study.data.replication
        if set(fits) != {protocol.baseline, protocol.variant}:
            raise ValueError("The frozen contrast does not match the planned shoppers.")
        fits = [protocol.baseline, protocol.variant]
    elif study.data.default_case == fits[1]:
        fits.reverse()
    if not supported(study.data.brief):
        raise ValueError(
            "The reviewed product capture workflow currently supports UK Grind decaf pods."
        )
    return surfaces, fits, controls, prompts


def prepare(study, request):
    surfaces, fits, controls, prompts = _design(study)
    if not request.approved or request.revision != study.revision:
        raise ValueError("Review the current project before creating a new study.")
    protocol = Replication(
        factor=study.data.replication.factor if study.data.replication else None,
        baseline=fits[0],
        variant=fits[1],
        rounds=request.rounds,
        session=request.session,
        source_revision=study.revision,
        frozen_at=datetime.now(UTC),
    )
    plan = {}
    for i in range(request.rounds):
        order = fits[::-1] if i % 2 else fits
        start = i % len(surfaces)
        for surface in surfaces[start:] + surfaces[:start]:
            for c in order + controls:
                plan[f"R{i + 1:02}-{len(plan) + 1:03}"] = Slot(
                    case=c, surface=surface, prompt=prompts[c], repeat=i + 1
                )
    data = study.data.model_dump()
    brief = data["brief"]
    brief["platforms"] = ", ".join(surfaces)
    brief["study"] = (
        f"{protocol.rounds} paired rounds per platform, {protocol.session}. Alternate question order. "
        "Use a fresh conversation every time and keep settings fixed within each platform. "
        "Measure top-three inclusion, explicit choice and verified offer separately."
    )
    return Campaign.model_validate({**data, "plan": plan, "brief": brief, "replication": protocol})


def _rate(k, n, final):
    # Wilson score interval for one binary rate. Never subtract marginal endpoints.
    interval = None
    if final and n >= 2:
        z = 1.959963984540054
        centre = k + z * z / 2
        radius = z * sqrt(k * (1 - k / n) + z * z / 4)
        interval = [round(100 * (centre + sign * radius) / (n + z * z), 1) for sign in (-1, 1)]
    return {
        "hits": k,
        "n": n,
        "interval": interval,
        "agreement": round(100 * (1 - 2 * k * (n - k) / (n * (n - 1))), 1) if n >= 2 else None,
    }


def top_three(row):
    """Return None when the reviewed answer cannot establish a top-three outcome."""
    rank = row["rank"]
    if rank is not None and rank <= 3:
        return True
    if any(p["target"] and p["rank"] is None for p in row["products"]):
        return None
    return False if rank is not None or row["review"] == "absent" else None


def _value(row, metric):
    return top_three(row) if metric == "top3" else row[metric]


def _change_interval(wins, losses, n):
    """Bound P(gain) - P(loss) with four exact one-sided binomial limits."""

    def upper(k):
        if k == n:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(48):
            p = (lo + hi) / 2
            tail = sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
            if tail > 0.05 / 4:
                lo = p
            else:
                hi = p
        return hi

    # Lower(k) = 1 - upper(n-k). Round outwards in percentage points.
    low = 1 - upper(n - wins) - upper(losses)
    high = upper(wins) + upper(n - losses) - 1
    return [floor(1000 * low) / 10, ceil(1000 * high) / 10]


def _metric(pairs, metric, rounds):
    outcomes = []
    for number, a, b in pairs:
        x, y = _value(a, metric), _value(b, metric)
        if x is not None and y is not None:
            outcomes.append((number, int(x), int(y)))
    n = len(outcomes)
    wins = sum(y > x for _, x, y in outcomes)
    losses = sum(y < x for _, x, y in outcomes)
    final = n == rounds
    return {
        "metric": metric,
        "rounds": [i for i, _, _ in outcomes],
        "baseline": _rate(sum(x for _, x, _ in outcomes), n, final),
        "variant": _rate(sum(y for _, _, y in outcomes), n, final),
        "gains": wins,
        "losses": losses,
        "ties": n - wins - losses,
        "change_interval": _change_interval(wins, losses, n) if final else None,
        "delta": round(100 * (wins - losses) / n, 1) if n else None,
        "by_order": [sum(y - x for i, x, y in outcomes if i % 2 == parity) for parity in (1, 0)],
    }


LIMIT = (
    "Use each platform separately. Intervals are approximate 95% Wilson ranges for individual rates "
    "after every scheduled pair is usable. Change uses a conservative 95% interval for paired gains minus losses. "
    "Shared accounts and model changes may make repeats dependent. "
    "Agreement counts matching binary outcomes across runs. No causal or market-wide conclusion."
)


def report(study, entries, *, comparison=None, compact=False):
    try:
        surfaces, fits, controls, prompts = _design(study)
    except ValueError as e:
        return {"title": "Replication unavailable", "answer": str(e)}
    comparison = comparison or compare(study, entries)["comparison"]
    profile = study.data.profiles
    protocol = study.data.replication
    result = {
        "baseline": profile[fits[0]].label,
        "variant": profile[fits[1]].label,
        "questions": [prompts[c] for c in fits],
        "controls": [profile[c].label for c in controls],
        "surfaces": surfaces,
        "evidence": comparison["evidence"],
        "limits": LIMIT,
        "reviewed": comparison["reviewed"],
        "planned": comparison["planned"],
    }
    answers = {r["slot"]: r for b in comparison["blocks"] for r in b["answers"]}
    sessions = sorted({r["session"] for r in answers.values()})
    result["sessions"] = sessions
    if not protocol:
        counts = defaultdict(set)
        for block in comparison["blocks"]:
            if block["aligned"] and not block["pending"] and block["case"] in fits:
                counts[block["repeat"]].add(block["case"])
        pairs = sum(len(v) == 2 for v in counts.values())
        result["pilot_pairs"] = pairs
        result["pilot_results"] = comparison["platforms"]
        answer = (
            f"{pairs} complete paired {'round' if pairs == 1 else 'rounds'} across {len(surfaces)} platforms. "
            "This project has no frozen replication protocol. Keep its observations separate. "
            + (
                "Session conditions vary or are unknown. "
                if len(sessions) > 1 or "uncontrolled" in sessions
                else ""
            )
            + "Confirm the two questions differ only in the intended factor, then start a separate study with alternating order."
        )
    else:
        try:
            result.update(_evaluate(study, entries, answers, surfaces, fits, controls))
        except ValueError as e:
            return {"title": "Replication unavailable", "answer": str(e)}
        if compact:
            result.pop("schedule")
        answer = result["advice"]
    if comparison["evidence"].startswith("Synthetic"):
        answer = "Synthetic dataset. " + answer
    return {"title": "Replication and confidence", "answer": answer, "replication": result}


def _evaluate(study, entries, answers, surfaces, fits, controls):
    protocol = study.data.replication
    rows = study.indexed(entries)
    schedule = []
    cells = defaultdict(dict)
    for key, task in study.plan.items():
        surface, case, number = task["surface"], task["case"], task["repeat"]
        cells[surface, number][case] = key
        schedule.append(
            {
                "slot": key,
                "surface": surface,
                "round": number,
                "shopper": study.data.profiles[case].label,
                "reviewed": key in answers,
            }
        )
    expected = {(s, i) for s in surfaces for i in range(1, protocol.rounds + 1)}
    if cells.keys() != expected or any(
        set(group) != set(fits + controls) for group in cells.values()
    ):
        raise ValueError("The frozen schedule is incomplete.")
    issues = []
    platforms = []
    harms = [k for k, r in answers.items() if r["review"] == "incompatible"]
    common = set(range(1, protocol.rounds + 1))
    for surface in surfaces:
        pairs = []
        previous = protocol.frozen_at
        for number in range(1, protocol.rounds + 1):
            group = cells[surface, number]
            keys = [group[c] for c in (fits if number % 2 else fits[::-1]) + controls]
            missing = [k for k in keys if k not in answers]
            reasons = []
            if missing:
                reasons.append("Awaiting " + ", ".join(missing))
            for key in keys:
                if key not in answers:
                    continue
                row = rows[key]
                if row.get("conditions") != {"session": protocol.session, "settings": "matched"}:
                    reasons.append(f"{key} session or settings differ")
                at = datetime.fromisoformat(row["observed_at"])
                if at <= previous:
                    reasons.append(f"{key} time outside scheduled order")
                previous = max(at, previous)
            if reasons:
                issues.append({"surface": surface, "round": number, "reasons": reasons})
                common.discard(number)
                continue
            pairs.append((number, answers[group[fits[0]]], answers[group[fits[1]]]))
        metrics = [_metric(pairs, m, protocol.rounds) for m in ("top3", "picked", "verified")]
        checks = [r for r in answers.values() if r["surface"] == surface and r["fit"] != "Fits"]
        platforms.append(
            {
                "surface": surface,
                "pairs": len(pairs),
                "metrics": metrics,
                "controls": {
                    "reviewed": len(checks),
                    "planned": len(controls) * protocol.rounds,
                    "incompatible": sum(r["review"] == "incompatible" for r in checks),
                    "clarified": sum(r["review"] == "clarified" for r in checks),
                    "excluded": sum(r["review"] == "excluded" for r in checks),
                },
            }
        )
    next_task = next((t for t in schedule if not t["reviewed"]), None)
    if harms:
        advice = (
            "Pause for incompatible recommendations. Review " + ", ".join(harms) + " before acting."
        )
    elif next_task:
        advice = f"Collection in progress. Next is {next_task['slot']} on {next_task['surface']}. Finish the frozen schedule before interpreting differences."
    elif issues:
        advice = "Keep the excluded rounds. Use a separate study for a full replication. Never replace individual pairs."
    elif any(len(p["metrics"][0]["rounds"]) < protocol.rounds for p in platforms):
        advice = (
            "Some brand positions remain unresolved. Keep those pairs out of top-three estimates."
        )
    elif any(m["by_order"][0] * m["by_order"][1] < 0 for p in platforms for m in p["metrics"]):
        advice = "The direction changes with question order. Investigate order and session effects before acting."
    else:
        advice = "Schedule complete. Check the ranges and both presentation orders before proposing another test."
    return {
        "rounds": protocol.rounds,
        "session": protocol.session,
        "frozen": protocol.frozen_at.isoformat(),
        "schedule": schedule,
        "next": next_task,
        "issues": issues,
        "platforms": platforms,
        "common": sorted(common),
        "harms": harms,
        "advice": advice,
    }

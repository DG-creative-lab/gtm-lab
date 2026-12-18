"""Count correct-blend destinations on a frozen study, holding recommendations fixed."""

from .. import reassessment, replication
from ..discovery import supported
from ..recommendations import compare
from . import blend_repair, diagnosis, variant_probe

TITLE = "Commercial impact and campaign recommendation"


def destinations(study, review):
    """Keep every related recommendation. Only replay independently supported identities."""
    eligible = {
        (r["item"], r["url"]): arm
        for arm, records in variant_probe.supporting_lines(study, review).items()
        for r in records
    }
    lines = []
    for row in review["lines"]:
        target = eligible.get((row["item"], row["url"]))
        reason = ""
        if row["flags"] or row["route"] == "Conflict":
            reason = "Disputed card or offer"
        elif not row["url"]:
            reason = "No destination"
        elif not target or row["route"] not in ("Variant link", "Shared page"):
            reason = "Outside the verified ten-pack links"
        if reason:
            target = None
        link = "shared" if target and row["url"] == variant_probe.URLS["shared"] else target
        lines.append(
            {
                **{k: row[k] for k in ("surface", "arm", "slot", "rank", "pick", "url", "flags")},
                "reason": reason,
                "link": link,
                "expected": diagnosis.NAMES[target] if target else None,
            }
        )
    return lines


def count(lines):
    return {
        "cards": len(lines),
        "answers": len({r["slot"] for r in lines}),
        "picks": len({r["slot"] for r in lines if r["pick"]}),
    }


def score(lines, settled):
    correct = [r for r in lines if r["link"] and settled[r["link"]] == r["expected"]]
    return {"selected": settled, **count(correct)}


def simulate(lines, traces):
    """Use the same saved state before and after. No weighting of histories or mechanisms."""

    def settled(mode, saved):
        return {r["arm"]: r["states"][-1] for r in traces[mode] if r["saved"] == saved}

    scenarios = []
    for saved in diagnosis.HISTORY:
        after = score(lines, settled("aligned", saved))
        for mode, (label, _) in diagnosis.RULES.items():
            if mode == "aligned":
                continue
            before = score(lines, settled(mode, saved))
            scenarios.append(
                {
                    "saved": saved,
                    "mode": mode,
                    "label": label,
                    "before": before,
                    "after": after,
                }
            )
    return scenarios


def campaign(lines, direct, shared):
    steps = []
    if direct["cards"]:
        surfaces = sorted({r["surface"] for r in lines if r["link"] in variant_probe.TARGETS})
        steps.append(
            f"Prioritise the exact links from {', '.join(surfaces)}. "
            "Ask Grind engineering to reproduce the issue on staging with fresh and saved profiles. Test both selectors through form submission. If the existing theme already works, hold the repair. Roll back on any wrong SKU or preference change."
        )
    if shared["cards"]:
        surfaces = sorted({r["surface"] for r in lines if r["link"] == "shared"})
        steps.append(
            f"Test variant-specific citations separately on {', '.join(surfaces)}. "
            "The shared URL carries no blend. Verify the selectors on staging before testing feed changes. Repeat the paired questions on a new sample and measure exact links and correct landings separately."
        )
    if any(r["reason"] for r in lines):
        steps.append(
            "Review missing URLs and disputed offers with each seller. Confirm pack, price and attribution before counting them."
        )
    steps.append(
        "For a commercial estimate, measure referred visits, selected SKUs, add-to-cart and completed orders against a control."
    )
    return steps


def paired(study, entries):
    """Require a complete, usable frozen study before comparing outcomes."""
    if not supported(study.data.brief) or not study.data.replication:
        raise ValueError(
            "Use a frozen UK Grind decaf replication project with reviewed ten-pack links."
        )
    comparison = compare(study, entries)["comparison"]
    protocol = replication.report(study, entries, comparison=comparison).get("replication")
    if not protocol:
        raise ValueError("Check the frozen study design before estimating impact.")
    if protocol["harms"] or protocol["issues"] or protocol["next"]:
        raise ValueError(protocol["advice"])
    return comparison, protocol


def report(study, entries):
    try:
        comparison, protocol = paired(study, entries)
    except ValueError as error:
        return {"title": TITLE, "answer": str(error)}
    return estimate(study, entries, comparison, protocol)


def estimate(study, entries, comparison, protocol):
    def hold(reason):
        return {"title": TITLE, "answer": reason}

    review = reassessment.report(study, entries, comparison=comparison, protocol=protocol)[
        "reassessment"
    ]
    lines = destinations(study, review)
    scored = [r for r in lines if r["link"]]
    if not scored:
        return hold(
            "No uncontested ten-pack destination to simulate. Review the product identity, seller and exact links first."
        )
    try:
        plan, _, winner, checksum = blend_repair.verified()
        _, diagnostic = diagnosis.verified()
        if winner != "render+startup" or plan["diagnostic"] != diagnostic["digest"]:
            raise ValueError("Unverified repair")
        for arm, (name, sku) in variant_probe.TARGETS.items():
            if not any(
                v["name"] == name
                and v["sku"] == sku
                and v["available"]
                and v["id"] == variant_probe.URLS[arm].split("=")[1]
                for v in plan["variants"]
            ):
                raise ValueError("Catalogue mismatch")
        scenarios = simulate(scored, diagnostic["traces"])
    except (ValueError, TypeError, KeyError, AttributeError, OSError):
        return hold(
            "Rebuild the local diagnosis and regression checks. The current evidence cannot support a repair estimate."
        )

    probe = variant_probe.select(study, review)
    profile, fresh = diagnosis.observations(probe)
    restricted = (probe.get("result") or {}).get("state") == "restricted"
    summary = [{k: r[k] for k in ("surface", "arm", "n")} for r in review["summary"]]
    controls = [
        answer
        for block in comparison["blocks"]
        if block["fit"] != "Fits"
        for answer in block["answers"]
        if any(p["target"] for p in answer["products"])
    ]
    suitable = sum(r["n"] for r in summary)
    total = protocol["reviewed"]
    direct = count([r for r in scored if r["link"] != "shared"])
    shared = count([r for r in scored if r["link"] == "shared"])
    steps = campaign(lines, direct, shared)
    main = next(s for s in scenarios if s["mode"] == "initial" and s["saved"] is None)
    before, after = main["before"], main["after"]
    answer = (
        f"{protocol['evidence']} · {total} responses, including {total - suitable} controls. "
        f"Of the {suitable} answers for compatible machines, {count(lines)['answers']} include Grind. "
        f"Of {len(lines)} related recommendations, we can model {len(scored)} and leave {len(lines) - len(scored)} unscored."
        f"\n\nIf the page stays on regular House and the shopper has no saved blend, the local simulation goes from {before['cards']} to {after['cards']} correct blend selections out of {len(scored)}. "
        f"That puts a correct link in {after['answers']} of {count(scored)['answers']} scored answers and matches {after['picks']} of {count(scored)['picks']} explicit picks. "
        "If the links already settle correctly, the gain is zero."
    )
    if shared["cards"]:
        answer += " The shared page still lacks a blend selector."
    if profile and all(profile.get(r["link"]) == "House" for r in scored):
        answer += " One browser profile showed House on each relevant URL. Its history and reading time were uncontrolled."
    if restricted:
        answer += " The controlled check stopped on restricted access. Keep public checks paused."
    answer += "\n\n" + steps[0] + " These counts cannot establish clicks, sales or ranking changes."
    return {
        "title": TITLE,
        "answer": answer,
        "impact": {
            "origin": "simulation",
            "evidence": protocol["evidence"],
            "total": total,
            "suitable": suitable,
            "summary": summary,
            "arms": {k: protocol[k] for k in ("baseline", "variant")},
            "control_mentions": [r["slot"] for r in controls],
            "related": count(lines),
            "scored": count(scored),
            "direct": direct,
            "shared": shared,
            "lines": lines,
            "scenarios": scenarios,
            "steps": steps,
            "profile": profile,
            "fresh": fresh,
            "restricted": restricted,
            "basis": probe["basis"],
            "repair": checksum,
            "revision": review["revision"],
        },
    }

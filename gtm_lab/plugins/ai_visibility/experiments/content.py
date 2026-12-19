"""Separate local product-card choices from a fresh consumer-platform occasion study."""

import re
from datetime import UTC, datetime
from typing import Literal

from pydantic import Field, StrictBool

from gtm_lab.campaigns.brief import Campaign
from gtm_lab.contracts import Value

from .. import competitors, reassessment, replication
from . import citations, commercial, variant_probe

TITLE = "Product content and recommendation experiments"
FACTORS = {
    "certification": (
        "Certification prominence",
        "Grind describes TÜV home composting in a brand article. Coverage of this exact pack needs confirmation.",
    ),
    "purchase": (
        "Purchase clarity",
        "Buy a single box once. No subscription required.",
    ),
}
OCCASION = " for after dinner"


class Approval(Value):
    basis: str = Field(pattern=r"^[a-f0-9]{64}$")
    approved: StrictBool


class Review(Approval):
    choices: list[Literal["Grind", "Torrié", "Neither"]] = Field(min_length=4, max_length=8)


def neutral(prompt):
    if prompt.casefold().count("after dinner") != 1 or not re.search(
        r" for after dinner(?=[.,?])", prompt
    ):
        raise ValueError("Use a single removable after-dinner phrase in the composting question.")
    return prompt.replace(OCCASION, "")


def cards(study, variants):
    """Move just one sentence. The complete evidence and competitor remain fixed."""
    page = citations.representation(study.merchant)[0]["page"]
    if (
        not page
        or page["currency"] != "GBP"
        or page["stock"] != "in_stock"
        or not re.fullmatch(r"[0-9]+\.\d{2}", page["price"])
    ):
        return None
    rival = {
        "title": "Torrié Decaf · 10 pods",
        "price": "£" + page["price"],
        "url": page["link"],
        "summary": "Home compostable. Torrié names TÜV on the product page. Buy once available.",
    }
    trials = []
    for j, v in enumerate(variants):
        for k, (factor, (_, sentence)) in enumerate(FACTORS.items()):
            for promoted in (False, True):
                trials.append(
                    {
                        "factor": factor,
                        "promoted": promoted,
                        "sku": v["sku"],
                        "first": "Grind" if (j + k) % 2 == 0 else "Torrié",
                        "title": v["title"],
                        "price": v["price"],
                        "url": v["url"],
                        "summary": "Home compostable." + (" " + sentence if promoted else ""),
                        "detail": " ".join(
                            f[1] for key, f in FACTORS.items() if key != factor or not promoted
                        ),
                    }
                )
    if not trials:
        return None
    # Within each pair keep card order fixed. Separate repeat exposures and alternate
    # which version comes first within each blend. Reopen in the same order.
    pairs = list(zip(trials[::2], trials[1::2], strict=True))
    pairs.sort(key=lambda pair: variant_probe.digest([study.project, pair]))
    order = [pair[::-1] if (pair[0]["first"] == "Grind") else pair for pair in pairs]
    return {"rival": rival, "trials": [pair[i] for i in (0, 1) for pair in order]}


def paired_picks(pairs, rounds):
    score = replication._metric(pairs, "picked", rounds)
    return {
        k: score[k]
        for k in ("baseline", "variant", "gains", "losses", "ties", "delta", "change_interval")
    }


def score_review(local, choices):
    trials = local["trials"]
    if len(choices) != len(trials):
        raise ValueError("Complete every card comparison before scoring.")
    results = []
    for factor, (label, _) in FACTORS.items():
        pairs = {}
        for t, choice in zip(trials, choices, strict=True):
            if t["factor"] == factor:
                pairs.setdefault(t["sku"], {})["summary" if t["promoted"] else "detail"] = choice
        results.append(
            {
                "label": label,
                "pairs": pairs,
                "before": sum(p["detail"] == "Grind" for p in pairs.values()),
                "after": sum(p["summary"] == "Grind" for p in pairs.values()),
            }
        )
    return results


def design(study, entries, comparison, protocol):
    baseline, prompt = protocol["questions"]
    if (
        "compost" not in prompt.casefold()
        or "compost" in baseline.casefold()
        or OCCASION not in baseline
    ):
        raise ValueError(
            "Start with a plain baseline and an after-dinner question adding home composting."
        )
    without = neutral(prompt)
    group = citations.benchmark(study, entries, comparison, protocol)["variant"]
    observed = []
    for theme in ("Certification", "One-off terms", "After-dinner flavour"):
        observed.append(
            {
                "label": theme,
                **{
                    brand: {"slots": group["themes"][brand][theme], "n": group["counts"][key]}
                    for brand, key in (("Torrié", "picked"), ("Grind", "grind_pick"))
                },
            }
        )
    review = reassessment.report(study, entries, comparison=comparison, protocol=protocol)[
        "reassessment"
    ]
    lines = commercial.destinations(study, review)
    variants = citations.drafts(study, lines)
    local = cards(study, variants)
    occasion = {
        "questions": [without, prompt],
        "surfaces": protocol["surfaces"],
        "rounds": protocol["rounds"],
        "session": protocol["session"],
        "controls": protocol["controls"],
        "planned": protocol["planned"],
    }
    basis = variant_probe.digest(
        [
            "content-v1",
            study.project,
            study.revision,
            study.board.stamp,
            study.merchant["checked"],
            observed,
            occasion,
            local,
        ]
    )
    saved = study.merchant.get("content_review")
    if local:
        local["result"] = (
            score_review(local, saved["choices"]) if saved and saved["basis"] == basis else None
        )
    return {
        "basis": basis,
        "evidence": protocol["evidence"],
        "total": protocol["reviewed"],
        "observed": observed,
        "local": local,
        "occasion": occasion,
        "prior": bool(saved and saved["basis"] != basis),
        "paused": (study.merchant.get("variant_probe") or {}).get("state") == "restricted",
        "sources": competitors.sources()[:3],
    }


def authorised(study, entries, action):
    if not action.approved or not study.data.replication or study.data.replication.factor:
        raise ValueError("Approve the current design in the original paired study.")
    plan = design(study, entries, *commercial.paired(study, entries))
    if plan["basis"] != action.basis:
        raise ValueError("The experiment changed. Ask for the current design.")
    return plan


def record(study, entries, action):
    plan = authorised(study, entries, action)
    local = plan["local"]
    if not local or study.merchant.get("content_review"):
        raise ValueError("A local review already exists or the evidence is incomplete.")
    result = score_review(local, action.choices)
    record = {
        "basis": plan["basis"],
        "choices": action.choices,
        "result": result,
        "at": datetime.now(UTC).isoformat(),
    }
    return {**study.merchant, "content_review": record}, result


def prepare(study, entries, action):
    """Reuse the frozen schedule generator. Change only the two suitable shopper prompts."""
    plan = authorised(study, entries, action)["occasion"]
    frozen = replication.prepare(
        study,
        replication.Request(
            revision=study.revision, approved=True, rounds=plan["rounds"], session=plan["session"]
        ),
    )
    data = frozen.model_dump()
    protocol = data["replication"]
    protocol["factor"] = "occasion"
    for case, label, prompt in zip(
        (protocol["baseline"], protocol["variant"]),
        ("Home composting · neutral", "Home composting · after dinner"),
        plan["questions"],
        strict=True,
    ):
        data["profiles"][case].update(label=label, aliases=[])
        for slot in data["plan"].values():
            if slot["case"] == case:
                slot["prompt"] = prompt
    data["brief"].update(
        goal="Does mentioning after dinner change the explicit pick when home composting is preferred?",
        primary="Paired change in Torrié picks by platform. Track Grind picks separately.",
    )
    return Campaign.model_validate(data)


def results(study, entries, comparison, protocol):
    """Score the new pairs only. Missing slots, deviations and harms block this path."""
    if neutral(protocol["questions"][1]) != protocol["questions"][0]:
        raise ValueError("The occasion questions differ beyond the occasion.")
    frozen = study.data.replication
    indexed = study.indexed(entries)
    cells = {
        (a["surface"], a["repeat"], b["case"]): citations.observation(a, indexed[a["slot"]])
        for b in comparison["blocks"]
        if b["fit"] == "Fits"
        for a in b["answers"]
    }
    platforms = []
    for surface in protocol["surfaces"]:
        scores = {}
        for brand, key in (("Torrié", "picked"), ("Grind", "grind_pick")):
            pairs = [
                (
                    i,
                    {"picked": cells[surface, i, frozen.baseline][key]},
                    {"picked": cells[surface, i, frozen.variant][key]},
                )
                for i in range(1, frozen.rounds + 1)
            ]
            scores[brand] = paired_picks(pairs, frozen.rounds)
        platforms.append({"surface": surface, **scores})
    return platforms


def report(study, entries):
    try:
        comparison, protocol = commercial.paired(study, entries)
        if study.data.replication.factor == "occasion":
            platforms = results(study, entries, comparison, protocol)
            findings = []
            for p in platforms:
                t = p["Torrié"]
                low, high = t["change_interval"]
                direction = (
                    "direction unresolved"
                    if low <= 0 <= high
                    else ("higher" if low > 0 else "lower")
                )
                findings.append(
                    f"{p['surface']} {t['baseline']['hits']} → {t['variant']['hits']} ({direction})"
                )
            return {
                "title": "Occasion experiment results",
                "answer": f"{protocol['evidence']} · Torrié picks across {protocol['rounds']} pairs per platform, neutral → after dinner. "
                + ", ".join(findings)
                + ". Keep account history and order effects in mind.",
                "contentExperiment": {"platforms": platforms, "limits": protocol["limits"]},
            }
        plan = design(study, entries, comparison, protocol)
    except ValueError as exc:
        return {"title": TITLE, "answer": str(exc)}
    cert, terms, _ = plan["observed"]

    def counts(item):
        return " and ".join(
            f"{len(item[b]['slots'])}/{item[b]['n']} {b} picks" if item[b]["n"] else f"no {b} picks"
            for b in ("Torrié", "Grind")
        )

    answer = (
        f"{plan['evidence']} · {plan['total']} responses including controls. In the composting question, certification wording appeared in {counts(cert)}. One-off terms appeared in {counts(terms)}. "
        "These are clues in the explanations. They cannot establish ranking causes."
        "\n\nTest the occasion first. Both original questions mention after dinner. A separate study keeps home composting fixed and removes only the occasion from one question. No new platform results yet."
    )
    if plan["local"]:
        if plan["local"]["result"]:
            answer += (
                "\n\nLocal reviewer choices for Grind, detail → summary. "
                + ", ".join(
                    f"{r['label']} {r['before']} → {r['after']} of {len(r['pairs'])}"
                    for r in plan["local"]["result"]
                )
                + ". One reviewer cannot predict platform behaviour."
            )
        else:
            answer += "\n\nThe local card tests move one sentence at a time. Choices are pending. Verify the exact pack’s certification and purchase terms before any publication."
    else:
        answer += " Review the exact variants, prices and availability before running local cards."
    if plan["paused"]:
        answer += " Public storefront checks remain paused."
    return {"title": TITLE, "answer": answer, "contentExperiment": plan}

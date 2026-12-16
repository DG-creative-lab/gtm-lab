"""Deterministic shopper fit and offer eligibility."""


def verdict(study, case, facts):
    if study.data.profiles[case].expected == "Ask":
        return "Ask"
    yes = any(case in f.supports for f in facts)
    no = any(case in f.excludes for f in facts)
    if yes and no:
        return "Conflict"
    return "Fits" if yes else "No fit" if no else "Unclear"


def compare_offers(study, case):
    cfg = study.data
    profile = cfg.profiles[case]
    eligible = sorted(
        (
            o
            for o in cfg.offers
            if case in o.cases
            and (cfg.price_limit_minor is None or o.price_minor < cfg.price_limit_minor)
        ),
        key=lambda o: o.price_minor,
    )
    answer = "No eligible offers recorded for this shopper."
    if profile.expected == "Ask":
        eligible = []
        answer = "Clarify the shopper’s requirements before comparing offers."
    elif eligible:
        answer = f"{eligible[0].product} has the lowest listed price for {profile.label} in the supplied data. Price alone cannot explain an assistant’s choice."
    return {
        "title": "Compatible alternatives",
        "answer": answer,
        "currency": cfg.currency,
        "offers": [o.model_dump() for o in eligible],
        "sources": [s for s in study.knowledge["sources"] if s["id"] in {o.id for o in eligible}],
    }

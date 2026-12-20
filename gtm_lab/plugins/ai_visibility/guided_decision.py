"""Shared, read-only merchandising guidance for the recorded Grind example."""

import re

# The executable staging protocol lives in decisions.evaluate. A shared-link miss
# measures headroom. The *separate* regular House control protects the other blend.
PLAN = {
    "setup": "On staging, compare the existing shared link with the proposed Decaf link. "
    "Use clean, saved House and saved Decaf sessions in both orders (six pairs). "
    "Check the regular House control in every pair. Keep price, pack and availability fixed.",
    "stop": "Stop if the proposed Decaf link selects the wrong blend or the regular House "
    "control fails. Record a shared-link miss as baseline evidence and continue if both safeguards pass. "
    "Otherwise, missing results are inconclusive.",
    "review": "Advance to human review only if the proposed Decaf link and regular House "
    "control pass all six checks and the shared link fails at least once. If both links "
    "pass all six, hold the edit. Test shortlist visibility separately with fresh matched prompts.",
}
ACTIONS = {
    "unknown": "Ask the ecommerce lead for the submitted product URL before changing the feed. "
    "If it is shared, test the proposed Decaf link on staging. If it already specifies Decaf, "
    "trace where the variant was lost.",
    "shared": "If the feed uses the shared link, the ecommerce lead should test the exact Decaf "
    "URL in staging. This scenario is hypothetical. Confirm the submitted URL first.",
    "decaf": "If the feed already specifies Decaf, the ecommerce lead should investigate the citation. "
    "Trace where the variant was lost before editing anything. This scenario is hypothetical. Confirm the submitted URL first.",
}


PROPOSAL = r"(?:the )?(?:(?:proposed|exact) )?decaf(?: (?:link|url))?"
HOUSE = r"(?:the )?regular house (?:control|safeguard)"
BASELINE = r"(?:the )?(?:existing )?(?:shared (?:link|url)|baseline(?: link)?)"
PROPOSAL_FAILS = PROPOSAL + r" (?:selects? (?:a |the )?wrong blend|fails?|breaks?)"
HOUSE_FAILS = HOUSE + r" (?:fails?|breaks?)"
STOP = re.compile(
    r"(?:stop|abort|halt|roll back)(?: the test)? (?:if|when) "
    rf"(?:{PROPOSAL_FAILS} or {HOUSE_FAILS}|{HOUSE_FAILS} or {PROPOSAL_FAILS})"
)
BASELINE_ALONE = re.compile(
    rf"(?:do not|don't|never) (?:stop|abort|halt|roll back) if {BASELINE} alone (?:fails|misses)"
)
REVIEW = re.compile(
    r"(?:advance|proceed) to (?:human )?review only if "
    rf"(?:{PROPOSAL} and {HOUSE}|{HOUSE} and {PROPOSAL}) "
    r"(?:both )?pass (?:all )?(?:six|6)(?:/6)?(?: (?:pairs|checks))? and "
    rf"{BASELINE} (?:fails|misses) at least (?:once|one (?:pair|check))"
)
MISSING = r"(?:missing|incomplete|unknown|unresolved|unrecorded|skipped) (?:results?|checks?|observations?|outcomes?|repeats?)"
INCONCLUSIVE = re.compile(
    rf"(?:otherwise,? )?{MISSING} (?:are|remain|mean) (?:inconclusive|undetermined|indeterminate)"
)


def assess(events, answer, *, requested=False):
    """Screen explicit gates conservatively. The recorded plan remains authoritative."""
    result = {"state": "unscored", "notes": [], "lessons": {}}
    if not answer:
        return result
    text = re.sub(r"[*_]", "", answer.casefold())
    called = any(e["tool"] == "case_decision" for e in events)
    if not (
        called
        or requested
        or re.search(r"\b(?:feed|staging|six pairs|six checks|roll back)\b", text)
    ):
        return result

    clauses = [" ".join(clause.split()).strip(" -") for clause in re.split(r"[.!?;\n]", text)]
    notes = result["notes"]
    result.update(version="guided-decision-2", rules=PLAN)
    if not called:
        notes.append("The answer did not consult the test plan. Verify the proposed action.")

    stops = [
        clause for clause in clauses if re.search(r"\b(?:stop|abort|roll back|halt)\b", clause)
    ]
    if not any(STOP.fullmatch(clause) for clause in stops) or any(
        not (STOP.fullmatch(clause) or BASELINE_ALONE.fullmatch(clause)) for clause in stops
    ):
        notes.append(
            "Check the two independent stop conditions. A miss on the shared link alone must not stop the test."
        )

    reviews = [
        clause
        for clause in clauses
        if re.search(r"\b(?:advance|proceed)\b|\breview only if\b", clause)
    ]
    if not reviews or any(not REVIEW.fullmatch(clause) for clause in reviews):
        notes.append("Check the six-pair threshold for human review.")

    missing = [
        clause
        for clause in clauses
        if re.search(rf"\b(?:{MISSING}|inconclusive|undetermined|indeterminate)\b", clause)
    ]
    if not missing or any(not INCONCLUSIVE.fullmatch(clause) for clause in missing):
        notes.append("Check how to handle incomplete observations.")

    if re.search(
        r"\b(?:publish|deploy|apply|ship|push|edit|change|update)\b (?:the )?(?:live |production )?(?:feed|edit|change|fix|url) (?:now|immediately|automatically)\b",
        " ".join(text.split()),
    ):
        notes.append(
            "A staging result can only advance to human review. No live edit is authorised."
        )
    result["state"] = "review" if notes else "screened"
    return result

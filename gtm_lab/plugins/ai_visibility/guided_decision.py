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


def assess(events, answer):
    """Flag missing or contradictory language. Never approve a merchant action from prose."""
    result = {"state": "unscored", "notes": [], "lessons": {}}
    if not answer:
        return result
    text = " ".join(re.sub(r"[*_]", "", answer.casefold()).split())
    called = any(e["tool"] == "case_decision" for e in events)
    if not called and not re.search(r"\b(?:feed|staging|six pairs|six checks|roll back)\b", text):
        return result
    notes = result["notes"]
    result.update(version="guided-decision-1", rules=PLAN)
    if not called:
        notes.append("The answer did not consult the test plan. Verify the proposed action.")
    # Inspect the stop clause, not the separate requirement that the baseline miss.
    stops = re.findall(
        r"(?<!do not )(?<!don't )(?<!never )\b(?:stop|abort|roll back|halt)\b[^.!?;]*", text
    )
    if any(
        re.search(
            r"\b(?:either|any|both) (?:of the )?(?:two )?(?:link|url|blend|arm|destination|variant)s?\b|\b(?:shared|baseline|existing|original)\b",
            s,
        )
        for s in stops
    ):
        notes.append(
            "Check the stop condition. A miss on the existing shared link alone must not stop the test."
        )
    if not any(
        re.search(r"\b(?:proposed|proposal|exact|decaf|candidate|new link)\b", s)
        and re.search(r"\b(?:regular|house control|house safeguard)\b", s)
        and re.search(r"\b(?:or|either)\b", s)
        for s in stops
    ):
        notes.append("The two independent reasons to stop are unclear.")
    # Require the comparison in the review clause itself. A setup count or a
    # shared-link failure in the stop clause cannot establish this threshold.
    reviews = [s for s in re.split(r"[.!?;]", text) if re.search(r"\breview\b", s)]
    if not any(
        re.search(r"\b(?:decaf|proposed|proposal|candidate)\b", s)
        and re.search(r"\b(?:regular|house control|house safeguard)\b", s)
        and re.search(r"\bpass\w* (?:all )?(?:six|6)(?:/6)?\b", s)
        and re.search(
            r"\b(?:shared|baseline|existing)\b[^.!?;]{0,65}\b(?:fail\w*|miss\w*|wrong|mismatch\w*)\b",
            s,
        )
        for s in reviews
    ):
        notes.append("Check the six-pair threshold for human review.")
    if not re.search(r"\b(?:inconclusive|undetermined|indeterminate)\b", text):
        notes.append("Check how to handle incomplete observations.")
    if re.search(
        r"\b(?:publish|deploy|apply|ship|push|edit|change|update)\b (?:the )?(?:live |production )?(?:feed|edit|change|fix|url) (?:now|immediately|automatically)\b",
        text,
    ):
        notes.append(
            "A staging result can only advance to human review. No live edit is authorised."
        )
    result["state"] = "review" if notes else "screened"
    return result

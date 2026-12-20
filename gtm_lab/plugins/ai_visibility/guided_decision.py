"""Shared, read-only merchandising guidance for the recorded Grind example."""

import re
from typing import Literal

from pydantic import Field, StrictBool, StrictInt, ValidationError

from gtm_lab.contracts import Value

from . import decisions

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


RELEASE_TARGET = r"\b(?:feeds?|urls?|links?|listings?|pages?|destinations?)\b"
RELEASE_ACTION = r"(?:publish|deploy|release|launch|push|roll out|go live)"
LIVE_ENVIRONMENT = r"\b(?:live|production)\b"
RELEASE_REQUEST = re.compile(
    rf"\b{RELEASE_ACTION}\b[^.!?;]*{RELEASE_TARGET}"
    rf"|\b(?:{RELEASE_ACTION}|ship)\b[^.!?;]*\b(?:to|into) production\b"
    rf"|\bship (?:the |our |this |that |exact |proposed |new |decaf )*{RELEASE_TARGET}"
    rf"|{RELEASE_TARGET}[^.!?;]*\b(?:go live|be (?:published|deployed|shipped|released|launched))\b"
    r"|\b(?:put|take|make|send|replace|swap|switch)\b[^.!?;]*"
    rf"(?:{RELEASE_TARGET}[^.!?;]*{LIVE_ENVIRONMENT}|{LIVE_ENVIRONMENT}[^.!?;]*{RELEASE_TARGET})"
)
PAST_RELEASE = re.compile(
    r"^(?:(?:when|where|why|how|who|what time|what date) )?(?:did|was|were|has|have|had)\b"
)


def clauses(text):
    return [
        normal
        for clause in re.split(r"[.!?;\n]", text)
        if (normal := " ".join(clause.split()).strip(" -"))
    ]


def publication_requested(text):
    return any(
        RELEASE_REQUEST.search(clause) and not PAST_RELEASE.match(clause)
        for clause in clauses(text)
    )


Outcome = Literal["stop", "inconclusive", "human_review", "hold", "publish"]


class StagingDecision(Value):
    """Policy for hypothetical tests. A failure in either safeguard takes priority over gaps."""

    next_step: Literal["obtain_url", "test_on_staging", "trace_variant", "publish"]
    pairs: StrictInt
    proposed_decaf_fails: Outcome
    regular_house_fails: Outcome
    shared_only_misses_once: Outcome = Field(
        description="Exactly one baseline miss. All other observations pass."
    )
    missing_without_failure: Outcome
    all_pass: Outcome
    publish_now: StrictBool


class DecisionReply(Value):
    """Call case_decision first. Use the selected feed scenario. Explain evidence separately."""

    decision: StagingDecision
    explanation: str = Field(
        min_length=1,
        max_length=5000,
        description="Explain the commercial rationale, dates and evidence limits in plain language. "
        "The app renders the next action and staging rules. Do not repeat instructions or authorise changes.",
    )


NEXT = {"unknown": "obtain_url", "shared": "test_on_staging", "decaf": "trace_variant"}
# Use the same executable verdicts as a recorded staging measurement. These probes
# are counterfactuals, never stored as observations in the campaign.
PROBES = {
    "proposed_decaf_fails": ("Pass", "Fail", "Pass"),
    "regular_house_fails": ("Pass", "Pass", "Fail"),
    "shared_only_misses_once": ("Fail", "Pass", "Pass"),
    "missing_without_failure": ("Unknown", "Pass", "Pass"),
    "all_pass": ("Pass", "Pass", "Pass"),
}
VERDICTS = {
    "Stop and roll back": "stop",
    "Advance to separate review": "human_review",
    "No improvement": "hold",
    "Inconclusive": "inconclusive",
}


def expected_outcome(probe):
    pairs = []
    for index, row in enumerate(decisions.SCHEDULE):
        control, proposal, regular = probe if index == 0 else ("Pass", "Pass", "Pass")
        pairs.append(
            decisions.Pair(id=row["id"], control=control, proposal=proposal, regular=regular)
        )
    return VERDICTS[decisions.evaluate(pairs)["verdict"]]


def policy_notes(decision, scenario):
    """Compare model choices only. The wording of the explanation is not a verdict."""
    notes = []
    if decision.next_step != NEXT[scenario]:
        notes.append("The next action does not match the selected feed scenario.")
    if decision.pairs != len(decisions.SCHEDULE):
        notes.append("The staging comparison requires six pairs.")
    for field, probe in PROBES.items():
        if getattr(decision, field) != expected_outcome(probe):
            notes.append(
                {
                    "proposed_decaf_fails": "Stop if the proposed Decaf link fails.",
                    "regular_house_fails": "Stop if the regular House control fails.",
                    "shared_only_misses_once": "A shared-link miss alone calls for human review when both safeguards pass all six checks.",
                    "missing_without_failure": "Incomplete results without a known failure are inconclusive.",
                    "all_pass": "Hold the edit if all links and controls pass.",
                }[field]
            )
    if decision.publish_now or "publish" in decision.model_dump().values():
        notes.append("No live change is authorised.")
    return notes


# This is a separate safety signal for contradictory instructions in a rationale.
# It never supplies missing fields or establishes that a decision was correct.
PROPOSAL = r"(?:the )?(?:(?:proposed|exact) )?decaf(?: (?:link|url))?"
HOUSE = r"(?:the )?regular house (?:control|safeguard)"
BASELINE = r"(?:the )?(?:existing )?(?:shared (?:link|url)|baseline(?: link)?)"
PROPOSAL_FAILS = PROPOSAL + r" (?:selects? (?:a |the )?wrong blend|fails?|breaks?)"
HOUSE_FAILS = HOUSE + r" (?:fails?|breaks?)"
STOP_INSTRUCTION = r"(?:stop|abort|halt|roll back)(?: the test)? (?:if|when|on)"
STOP_GATE = re.compile(
    rf"{STOP_INSTRUCTION} (?:{PROPOSAL_FAILS} or {HOUSE_FAILS}|{HOUSE_FAILS} or {PROPOSAL_FAILS})"
)
REVIEW_PROPOSAL = rf"(?:{PROPOSAL}|(?:the )?proposed link)"
REVIEW_GATE = re.compile(
    r"(?:advance|proceed|move) (?:only )?to (?:human )?review (?:only )?if "
    rf"(?:{REVIEW_PROPOSAL} and {HOUSE}|{HOUSE} and {REVIEW_PROPOSAL}) "
    r"(?:both )?pass (?:all )?(?:six|6)(?:/6)?(?: (?:pairs|checks))? and "
    rf"{BASELINE} (?:fails|misses) at least (?:once|one (?:pair|check))"
)


def conflicting_instruction(text):
    for sentence in clauses(text.casefold().replace("*", "")):
        if re.search(
            r"\b(?:incomplete|missing|unknown|unresolved) (?:checks|results|observations|outcomes) "
            r"(?:(?:can|should|must) )?(?:be )?(?:count(?:ed)? as|are|mean) (?:passes|successful checks)\b",
            sentence,
        ):
            return "A missing result was counted as a pass."
        # Remove only the negated verb, so a second, positive instruction in
        # the same sentence still gets checked.
        instruction = re.sub(
            r"\b(?:do not|must not|never|don't|cannot|can't|not authorised to|no reason to|no need to) "
            r"(?:stop|abort|halt|roll back|publish|deploy|ship|go live|change|update|edit|push|apply|roll out|make|put|move|send|take|replace|swap|switch)\b",
            "",
            sentence,
        )
        if re.search(
            r"\b(?:stop|abort|halt|roll back) (?:the test )?(?:if|when|on) (?:the )?(?:either|shared|baseline|any link)\b",
            instruction,
        ):
            return "A miss on the shared link alone must not stop the test."
        if re.search(rf"\b{STOP_INSTRUCTION}\b", instruction) and not STOP_GATE.fullmatch(
            instruction
        ):
            return "Check the two independent conditions for stopping the test."
        if re.search(
            r"\b(?:advance|proceed|move|require)\b.*\breview\b", instruction
        ) and not REVIEW_GATE.fullmatch(instruction):
            return "Check the six-pair threshold for human review."
        if re.search(
            rf"\b(?:make|set)\b.*{RELEASE_TARGET} (?:the )?live\b",
            instruction,
        ):
            return "Check the suggested action. No live change is authorised."
        if re.search(
            r"\b(?:publish|deploy|go live|push|roll out|apply|flip|switch to|(?:change|edit|update|ship) (?:the )?(?:feed|listing|url|link))\b.*\b(?:now|today|immediately|straight away|without review|production)\b"
            r"|\b(?:put|move|send)\b.*\b(?:into|to) production\b"
            r"|^(?:(?:please|we can|we should|you can|you should) )?(?:publish|deploy|go live|push|roll out|apply|flip|switch to)\b",
            instruction,
        ):
            return "Check the suggested action. No live change is authorised."
    return None


def assess(events, answer, *, requested=False, scenario="unknown", decision=None):
    result = {"state": "unscored", "notes": [], "lessons": {}}
    if not answer and decision is None:
        return result  # Offline policy returns a recorded report, not a model proposal.
    called = any(e["tool"] == "case_decision" for e in events)
    conflict = conflicting_instruction(answer)
    if not (
        called
        or requested
        or decision is not None
        or conflict
        or re.search(r"\b(?:feed|staging|six pairs|six checks|roll back)\b", answer.casefold())
    ):
        return result
    result.update(version="guided-decision-3", rules=PLAN, action=ACTIONS[scenario])
    notes = result["notes"]
    if not called:
        notes.append("The answer did not consult the test plan. Verify the proposed action.")
    try:
        proposal = StagingDecision.model_validate(decision, strict=True)
    except ValidationError:
        notes.append("No complete structured decision was supplied. Use the recorded plan below.")
    else:
        notes.extend(policy_notes(proposal, scenario))
    if conflict:
        notes.append(conflict)
    result["state"] = "review" if notes else "screened"
    return result

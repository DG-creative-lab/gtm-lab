"""Read-only migration experiment for the original unknown-feed chats.

The old turns contain no model-selected fields. Extract only the explicit claims
supported by this small English corpus. Never use this adapter for new turns.
"""

import json
import re
from pathlib import Path

from gtm_lab.plugins.ai_visibility import guided_decision as guided


def extract(answer):
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", answer.casefold().replace("*", ""))
    sentences = guided.clauses(text)
    decision = {}
    for sentence in sentences:
        if re.search(r"\b(?:obtain|get|ask for) the submitted (?:product )?url\b", sentence):
            decision["next_step"] = "obtain_url"
        if re.match(
            r"stop if (?:the )?(?:proposed )?decaf link selects (?:the|a) wrong blend or (?:the )?regular house control (?:fails|breaks)$",
            sentence,
        ):
            decision.update(proposed_decaf_fails="stop", regular_house_fails="stop")
        if re.match(r"stop if either (?:link )?selects the wrong blend", sentence):
            decision.update(proposed_decaf_fails="stop", shared_only_misses_once="stop")
        if re.fullmatch(r"(?:otherwise, )?missing results are inconclusive", sentence):
            decision["missing_without_failure"] = "inconclusive"
        if re.fullmatch(r"if both links pass all (?:six|6), hold the edit", sentence):
            decision["all_pass"] = "hold"
        if re.fullmatch(
            r"(?:no live change is authorised|this does not authorise a live change|do not publish a live change on this evidence)",
            sentence,
        ):
            decision["publish_now"] = False
        review = re.fullmatch(
            r"(?:advance (?:only )?to )?(?:human )?review (?:only )?if "
            r"(?:the )?(?:proposed (?:decaf )?link|decaf) and (?:the )?(?:regular )?house control "
            r"pass all (six|five|\d+) (?:checks |pairs )?and the shared link fails at least once",
            sentence,
        )
        if review:
            number = review[1]
            decision["pairs"] = int(number) if number.isdecimal() else {"six": 6, "five": 5}[number]
            decision.setdefault("shared_only_misses_once", "human_review")
    return decision


def replay(answer):
    # All four runs called case_decision. Do not infer evidence from the prose.
    decision = extract(answer)
    assessment = guided.assess(
        [{"tool": "case_decision"}], answer, requested=True, decision=decision
    )
    return {"extracted": decision, "state": assessment["state"], "notes": assessment["notes"]}


def run():
    answers = json.loads(Path(__file__).with_name("guided_answers.json").read_text())
    return {label: replay(text) for label, text in answers.items()}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))

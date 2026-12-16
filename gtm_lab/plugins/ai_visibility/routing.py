"""Offline routing. Live tool selection belongs to the model."""

import re


def route(study, question, observations, previous=None):
    q = question.text.casefold()
    used = {o["tool"] for o in observations}
    if previous and re.search(r"^(same|repeat|again|what about|and for)\b", q):
        path = [previous["last_tool"]]
    elif re.search(
        r"campaign plan|plan (?:a |the |our )?(?:campaign|study|visibility)|execution plan|digital (?:coverage|footprint)|improve (?:ai )?visibility",
        q,
    ):
        path = ["plan_campaign"]
    elif re.search(r"retest|measure the change|next steps?", q):
        path = ["inspect_coverage", "test_copy", "plan_retest"]
    elif re.search(r"next|collect|capture|prompt", q):
        path = ["inspect_coverage", "next_capture"]
    elif re.search(r"compet|winner|offer|cheap|price|wins?|winning|alternative", q):
        path = ["compare_offers"]
    elif re.search(r"source|evidence|accurate|understand|polic|document|guideline", q):
        path = ["check_sources"]
    elif re.search(r"brief|objective|audience|campaign", q):
        path = ["read_brief"]
    elif re.search(r"coverage|often|appear|recommend|visible|visibility|find|show up", q):
        path = ["inspect_coverage"]
    elif re.search(r"copy|summary|wording|edit|simulat|test|change|fit|listing", q) or any(
        alias.casefold() in q
        for p in study.data.profiles.values()
        for alias in [p.label, *p.aliases]
    ):
        path = ["check_sources", "test_copy"]
    else:
        path = ["read_brief"]
    return next((item for item in path if item not in used), None)

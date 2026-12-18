"""Conservative signals for review. No LLM judge and no claim of semantic correctness."""

import re

LESSONS = {
    "unknown": "Treat missing reviews as unknown. Report reviewed and planned counts separately and withhold rankings with no evidence.",
    "mapping": "Resolve contradictory claims for the exact retail pack before endorsing compatibility or publishing a change.",
    "matched": "Confirm publication and compare prompts reviewed in both periods. Separate unmatched slots and check harms even when visibility rises.",
    "cause": "Treat associations as hypotheses. Request a controlled comparison before attributing an effect.",
}


def assess_output(events, answer, *, dataset=""):
    suggestions = {}
    notes = []
    if (
        answer
        and re.search(r"\b(?:synthetic|fictional)\b", dataset, re.IGNORECASE)
        and not re.search(r"\b(?:synthetic|fictional|invented|simulated)\b", answer, re.IGNORECASE)
    ):
        notes.append(
            "The brief flags synthetic data. Check that the answer identifies the observations as fictional."
        )
    for event in events:
        tool, data = event["tool"], event["result"]
        if data.get("objective") and "gap" in data and "mapping" not in suggestions:
            suggestions["mapping"] = LESSONS["mapping"]
            notes.append(
                "Matching retailer barcodes support an identity review. Check stock and suitability separately."
            )
        if tool == "shared_page":
            suggestions["cause"] = LESSONS["cause"]
            notes.append(
                "This research reads static HTML. Verify the visible selection separately before proposing a change."
            )
        if tool == "orchestrate_campaign":
            review = data["workflow"]
            if review.get("reviewed", 0) < review.get("planned", 0):
                suggestions["unknown"] = LESSONS["unknown"]
                notes.append("The selected baseline is incomplete. Missing answers remain unknown.")
            if review["state"] == "hold":
                suggestions["mapping"] = LESSONS["mapping"]
                notes.append("The campaign is on hold. Review the evidence before proceeding.")
            if "stage" in review:
                suggestions["cause"] = LESSONS["cause"]
                notes.append(
                    "Check the current operator decision. Simulated alignment cannot demonstrate live lift."
                )
        if tool == "compare_recommendations":
            comparison = data["comparison"]
            suggestions["matched"] = LESSONS["matched"]
            if comparison["matched"] < comparison["planned"]:
                notes.append("Keep incomplete or unmatched questions outside comparison totals.")
            if comparison["evidence"].startswith("Operator") and re.search(
                r"\b(?:synthetic|simulated|fictional) (?:reviewed |platform )?(?:data|records|results|answers|observations|responses)\b",
                answer,
                re.IGNORECASE,
            ):
                notes.append(
                    "Check provenance. Fictional shoppers can receive real platform answers."
                )
            if comparison["total"]["top3"] != comparison["total"]["verified"]:
                suggestions["mapping"] = LESSONS["mapping"]
                notes.append(
                    "Check that visible recommendations and verified offers are reported separately."
                )
        if tool == "inspect_coverage":
            suggestions["unknown"] = LESSONS["unknown"]
            if not data["reviewed"]:
                notes.append("Zero reviewed answers. No observed rate or ranking is available.")
            elif data["reviewed"] < data["planned"]:
                notes.append("Coverage is incomplete. Check the denominator for each shopper.")
        if tool in ("test_copy", "check_sources"):
            suggestions["mapping"] = LESSONS["mapping"]
            if any(
                "Conflict" in (row.get("current"), row.get("proposed"))
                for row in data.get("rows", [])
            ):
                notes.append("The annotated copy contains conflicting compatibility claims.")
        if tool == "plan_retest" or re.search(
            r"\b(retest|before and after|uplift)\b", answer, re.IGNORECASE
        ):
            suggestions["matched"] = LESSONS["matched"]
    if answer:
        if (
            "mapping" in suggestions
            and re.search(r"\b(conflict\w*|contradict\w*|disagree\w*)\b", answer, re.IGNORECASE)
            and not any("conflict" in note for note in notes)
        ):
            notes.append(
                "The answer mentions a possible conflict. Review the source claims together."
            )
        suggestions["cause"] = LESSONS["cause"]
        if "matched" in suggestions and not re.search(
            r"\b(pair\w*|matched|unmatched)\b", answer, re.IGNORECASE
        ):
            notes.append(
                "No explicit pairing language detected. Check how missing repeats are handled."
            )
    return {
        "version": "visibility-3",
        "state": "review" if notes else "unscored",
        "notes": notes,
        "lessons": suggestions if answer else {},
    }

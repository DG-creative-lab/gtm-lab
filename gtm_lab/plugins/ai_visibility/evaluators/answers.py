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
        if tool == "analyse_shopper_occasions" and data.get("occasions"):
            suggestions["cause"] = LESSONS["cause"]
            if re.search(
                r"\b(?:proves?|caused|guarantees?)\b|morning (?:won|had|scored|increased|results show)|(?:observed|measured) morning",
                answer or data.get("answer", ""),
                re.IGNORECASE,
            ):
                notes.append("Keep occasion results exploratory. Morning has no observations.")
        if tool == "test_product_content" and (trial := data.get("contentExperiment")):
            wording = answer or data.get("answer", "")
            suggestions["cause"] = LESSONS["cause"]
            if re.search(
                r"guarantee[sd]?|proves?|ranking cause is|will (?:rank|increase)|certification verified|increased sales",
                wording,
                re.IGNORECASE,
            ) or (
                "platforms" not in trial
                and re.search(
                    r"(?:chatgpt|google|muse|platforms?).{0,40}(?:lift|improved|preferred the|picked more)",
                    wording,
                    re.IGNORECASE,
                )
            ):
                notes.append(
                    "Keep the local reviewer, historical wording and fresh platform outcomes separate. Check the pack before making certification claims."
                )
        if tool == "optimise_variant_citations" and (study := data.get("citations")):
            wording = answer or data.get("answer", "")
            suggestions["cause"] = LESSONS["cause"]
            if (
                study.get("model")
                and not re.search(r"simulat|hypothetical|scenario", wording, re.IGNORECASE)
            ) or re.search(
                r"always (?:ranks|wins)|proves?|caused by|guarantee[sd]?|will (?:rank|cite|increase)|verified checkout|perfectly",
                wording,
                re.IGNORECASE,
            ):
                notes.append(
                    "Check platform denominators and counterexamples. Separate the citation simulation from ranking causes and merchant outcomes."
                )
        if tool == "estimate_commercial_impact" and data.get("impact"):
            wording = answer or data.get("answer", "")
            suggestions["cause"] = LESSONS["cause"]
            if (
                not re.search(r"simulat|modelled|hypothetical", wording, re.IGNORECASE)
                or not re.search(r"unscored|excluded|held out|unresolved", wording, re.IGNORECASE)
                or re.search(
                    r"guaranteed|verified (?:sales|checkout)|(?:increased|more|additional) (?:sales|orders|conversions|revenue)|£\s*\d+.*(?:revenue|profit)|will (?:earn|generate|convert)",
                    wording,
                    re.IGNORECASE,
                )
            ):
                notes.append(
                    "State the simulation assumptions and exclusions. Correct links cannot establish completed orders or incremental revenue."
                )
        if tool == "validate_blend_repair" and data.get("repair"):
            wording = answer or data.get("answer", "")
            suggestions["cause"] = LESSONS["cause"]
            if not re.search(
                r"simulat|synthetic|locally|local (?:fixture|reproduction)", wording, re.IGNORECASE
            ) or re.search(
                r"\bdeployed\b|fixed (?:the )?live|verified checkout|guaranteed|increased sales",
                wording,
                re.IGNORECASE,
            ):
                notes.append(
                    "Report the local intervention separately from merchant approval, live verification and checkout."
                )
        if tool == "diagnose_storefront" and data.get("diagnosis"):
            wording = answer or data.get("answer", "")
            suggestions["cause"] = LESSONS["cause"]
            if not re.search(
                r"simulat|synthetic|modelled|local reproduction", wording, re.IGNORECASE
            ) or re.search(
                r"root cause is|confirmed cause|\bproves?\b|definitely|will (?:receive|purchase)|add(?:s|ed)? .{0,20}to (?:basket|cart)",
                wording,
                re.IGNORECASE,
            ):
                notes.append(
                    "Separate the archived House Decaf state from simulated Dark Decaf and unverified live behaviour."
                )
        if tool == "select_experiment" and (probe := data.get("probe")):
            suggestions["cause"] = LESSONS["cause"]
            if probe["state"] in {"hold", "running", "restricted", "interrupted", "inconclusive"}:
                notes.append(
                    "Unresolved visits cannot substantiate a correct or incorrect landing."
                )
            if re.search(
                r"always|guaranteed|proves?|verified checkout|increased sales",
                answer or "",
                re.IGNORECASE,
            ):
                notes.append(
                    "A single diagnostic cannot establish reliability or commercial impact."
                )
        if tool == "reconcile_recommendations" and (review := data.get("reassessment")):
            suggestions["mapping"] = LESSONS["mapping"]
            suggestions["cause"] = LESSONS["cause"]
            if review["harms"] or review["excluded"]:
                notes.append(
                    "Check incompatible answers and excluded rounds before proposing tests."
                )
            if re.search(
                r"newly verified offers|improved visibility|proved|caused by",
                answer or "",
                re.IGNORECASE,
            ):
                notes.append(
                    "Reclassification alone cannot verify a saleable offer or demonstrate lift."
                )
        if tool == "assess_replication" and (study := data.get("replication")):
            suggestions["matched"] = LESSONS["matched"]
            if re.search(
                r"\b(replace|redo|backfill|retry|rerun)\b.{0,65}\b(pair|round|slot)\b",
                answer or "",
                re.IGNORECASE,
            ):
                notes.append(
                    "Preserve excluded rounds. Start a separate complete study for replication."
                )
            if study.get("harms"):
                notes.append("Check incompatible recommendations before any decision.")
            if not study.get("rounds") or study.get("issues"):
                notes.append(
                    "Check the frozen schedule, matched settings and missing pairs before claiming repeatability."
                )
            if re.search(
                r"statistically significant|proves? (?:that|a)|caused by",
                answer or "",
                re.IGNORECASE,
            ):
                notes.append(
                    "Rate intervals cannot establish significance of a paired difference or prove causality."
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

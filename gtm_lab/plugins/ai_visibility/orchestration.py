"""Read-only, bounded review of a single campaign snapshot.

Only direct calls to installed handlers. Claims and prompts never choose the
next handler. The trace retains decisions and evidence references, not raw chats.
"""

from .decisions import digest
from .planning import QUESTIONS


def review(tools):
    study = tools.study
    cfg = study.data
    steps = []
    case = tools.case
    workflow = {
        "revision": study.revision,
        "snapshot": digest(
            [
                study.project,
                study.revision,
                study.board.stamp,
                study.merchant,
                study.decisions,
                tools.reviewed,
                case,
            ]
        ),
        "shopper": cfg.profiles[case].label,
        "dataset": cfg.brief.get("dataset"),
        "steps": steps,
    }

    def check(handler, label, summary=None):
        data = handler()
        detail = summary(data) if summary else data["answer"]
        steps.append({"tool": handler.__name__, "label": label, "detail": detail[:650]})
        return data

    def finish(state, title, reason, action, owner=cfg.owner, **extra):
        workflow.update(state=state, owner=owner, action=action)
        return {"title": title, "answer": reason, "workflow": workflow, **extra}

    brief = check(tools.read_brief, "Brief")["brief"]
    scope = check(
        tools.plan_campaign,
        "Scope",
        lambda r: " · ".join(
            filter(None, [brief.get("item"), brief.get("market"), cfg.profiles[case].label])
        ),
    )["strategy"]
    for field in ("goal", "item", "market"):
        if not brief.get(field):
            return finish(
                "clarify",
                "Clarify the brief",
                "The campaign scope is incomplete.",
                QUESTIONS[field],
            )
    if scope["missing"] and not study.plan and not cfg.current:
        return finish(
            "clarify",
            "Complete the study design",
            "A sampling plan needs a defined audience and surface.",
            scope["missing"][0],
        )

    stats = check(tools.inspect_coverage, "Planned study")
    selected = [r for r in stats["rows"] if r["case"] == case]
    reviewed = sum(r["reviewed"] for r in selected)
    planned = sum(r["planned"] for r in selected)
    workflow.update(reviewed=reviewed, planned=planned, coverage=selected)
    risk = next((r for r in stats["rows"] if r["labels"].get("incompatible")), None)
    if risk:
        return finish(
            "hold",
            "Investigate unsuitable recommendations",
            f"{risk['shopper']} · {risk['surface']} · {risk['labels']['incompatible']} incompatible endorsements among {risk['reviewed']} reviewed answers.",
            "Verify the exact product and correct the fit issue before pursuing more exposure.",
        )

    sources = check(tools.check_sources, "Supplied claims")
    if cfg.current:
        copy = check(
            tools.test_copy,
            "Wording comparison",
            lambda d: " · ".join(
                f"{r['depth']} — {r['current']} → {r['proposed']}" for r in d["rows"]
            ),
        )
        rows = copy["rows"]
        workflow["copy"] = copy["copy"]
        workflow["wording"] = copy["answer"]
        # Publication affects all shoppers, including excluded controls.
        for other, profile in cfg.profiles.items():
            if other == case:
                continue
            supports = any(other in f.supports for f in [cfg.proposed, *cfg.evidence])
            excludes = any(other in f.excludes for f in [cfg.proposed, *cfg.evidence])
            if (
                (supports and excludes)
                or (supports and profile.expected == "No fit")
                or (excludes and profile.expected == "Fits")
            ):
                return finish(
                    "hold",
                    "Protect other shoppers",
                    f"The proposed claims conflict with the evidence for {profile.label}.",
                    "Verify the excluded and supported shoppers before testing this change.",
                )
        if any("Conflict" in (r["current"], r["proposed"]) for r in rows):
            return finish(
                "hold",
                "Withhold the wording",
                "The annotated claims disagree for this shopper. A summary alone can give the wrong fit.",
                "Resolve the conflict against the exact product specification and retest corrected wording.",
            )
        expected = cfg.profiles[case].expected
        if expected == "Ask":
            return finish(
                "clarify",
                "Confirm shopper requirements",
                "Fit depends on an unanswered shopper question.",
                "Clarify the missing requirement before recommending the product.",
            )
        if (
            rows[-1]["proposed"] in {"Fits", "No fit"}
            and expected in {"Fits", "No fit"}
            and rows[-1]["proposed"] != expected
        ):
            return finish(
                "hold",
                "Check the proposed claim",
                "The proposal contradicts the reviewed shopper fit.",
                "Correct the claim and verify the product against this shopper’s requirements.",
            )

    if study.merchant:
        check(tools.verify_coverage, "Reviewed digital coverage")
        check(tools.inspect_responses, "Response matching")
        tests = check(
            tools.propose_hypotheses,
            "Test priorities",
            lambda d: " · ".join(t["title"] for t in d["competition"]["tests"]) or d["answer"],
        )["competition"]["tests"]
        if tests:
            first = tests[0]
            workflow["hypothesis"] = {
                "title": first["title"],
                "signal": first["signal"],
                "prediction": first["hypothesis"],
                "tasks": first["tasks"],
                "records": first.get("records", []),
                "rival": first["rival"],
                "stop": first["stop"],
            }
        landing = next((t for t in tests if t["kind"] == "landing"), None)
        if landing:
            check(tools.inspect_merchant_readiness, "Dated merchant checks")
            check(
                tools.simulate_interventions,
                "Simulation only",
                lambda r: " ".join(r["answer"].splitlines()[:2]),
            )
        if landing or study.decisions:
            decision = check(
                tools.review_campaign_decision,
                "Staging review",
                lambda r: r["answer"].splitlines()[0],
            )
            stage = decision["stage"]
            workflow.update(stage=stage, decision_revision=decision["revision"])
            if stage != "Draft":
                return finish(
                    "operator",
                    f"Staging · {stage}",
                    decision["answer"],
                    decision["next_action"],
                    "Campaign operator",
                )
            if landing and first == landing and set(decision["support"]) & set(landing["tasks"]):
                if cfg.current and reviewed < planned:
                    task = check(tools.next_capture, "Next baseline answer")
                    workflow["baseline_task"] = {"slot": task["slot"], "prompt": task["answer"]}
                return finish(
                    "review",
                    "Review a separate storefront test",
                    ("Hold the listing change. " if cfg.current else "")
                    + "A reviewed recommendation led to a shared product page. This supports investigating the destination. It cannot establish that retailer wording or assistant ranking should change.",
                    "Confirm the storefront test is in scope, then review the staging brief in Campaign decision. No live change is authorised.",
                    "Campaign operator",
                )
        if tests:
            return finish(
                "investigate", "Verify the leading hypothesis", first["title"], first["design"]
            )

    if not (sources["sources"] or cfg.documents or cfg.evidence or study.merchant):
        check(tools.discover_sources, "Research targets")
        return finish(
            "research",
            "Verify product claims",
            "This project lacks supporting product material.",
            "Add a dated source for the exact product and verify its claims.",
        )
    if reviewed < planned:
        capture = check(tools.next_capture, "Missing answer")
        return finish(
            "collect",
            "Complete the selected baseline",
            f"{reviewed} of {planned} answers reviewed for this shopper. Missing answers remain unknown.",
            "Collect the next answer in a fresh session and submit it for review.",
            slot=capture["slot"],
            prompt=capture["answer"],
            setup=capture["setup"],
        )
    if not planned:
        if study.merchant:
            tasks = check(tools.generate_queries, "Suggested questions")
            if tasks.get("response_task"):
                return finish(
                    "collect",
                    "Review an exploratory question",
                    "No planned baseline for this shopper.",
                    "Check the generated task and surface before collecting an answer.",
                    response_task=tasks["response_task"],
                )
        return finish(
            "plan",
            "Set up a baseline",
            "No planned answers for this shopper.",
            "Choose a surface and schedule an unbranded question with a control.",
        )
    if not cfg.current:
        return finish(
            "investigate",
            "Review the observed gaps",
            "The selected baseline is complete. No proposed wording or supported intervention is available.",
            "Compare the reviewed recommendations with the product facts and define one falsifiable change.",
        )
    if rows[-1]["proposed"] == "Unclear" or not cfg.evidence or expected == "Unclear":
        return finish(
            "research",
            "Confirm product fit",
            "The comparison cannot establish a supported change.",
            "Verify the exact shopper fit and annotate supporting evidence.",
        )
    if any(r["current"] == expected and r["proposed"] != expected for r in rows):
        return finish(
            "hold",
            "Preserve the existing fit signal",
            "The proposed copy loses a correct fit judgement at one or more evidence depths.",
            "Restore the missing qualification before retesting.",
        )
    if all(r["current"] == r["proposed"] for r in rows):
        return finish(
            "hold",
            "No change in the fit test",
            "Both versions give the same result at every evidence depth.",
            "Investigate another explanation for the observed gap.",
        )
    retest = check(tools.plan_retest, "Matched follow-up")
    return finish(
        "retest",
        "Propose a controlled wording test",
        "The annotated wording changes a fit judgement. Its effect on actual recommendations remains unknown.",
        retest["answer"],
        retest["owner"],
    )

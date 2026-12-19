"""One bounded, evidence-led probe of the ten-pack storefront per approved plan."""

import json
import os
import subprocess
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool

from gtm_lab.contracts import Value

from .. import merchant_pages as pages
from ..identity import variant_listings
from . import landing

DRIVER = landing.DRIVER.with_name("variant-probe.mjs")
URLS = {
    "house": pages.HOUSE,
    "dark": pages.DARK,
    "shared": pages.TASTER,
}
TARGETS = {"house": ("House Decaf", "PODTRIAL-D"), "dark": ("Dark Decaf", "PODTRIAL-E")}
VERSION = "grind-selector-v1"
DEFER = {
    "integrity": "Check these disputed cards separately with the same seller and pack. Exclude them from landing support.",
    "occasion": "Requires new, randomised shopper questions. First check the selected blend.",
    "certification": "Requires verified certification and a controlled copy comparison.",
}
LIMIT = "One isolated desktop visit per link. Two readings of the same visit are dependent. No checkout, reliability, ranking or sales inference."


class Approval(Value):
    basis: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved: StrictBool


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def reservation(basis):
    return {
        "basis": basis,
        "state": "running",
        "reserved": datetime.now(UTC).isoformat(),
        "advice": "This check was reserved. Refresh for the result. Do not repeat a stalled run.",
        "rows": [],
    }


def saved_result(merchant):
    result = merchant.get("variant_probe")
    if result and result["state"] == "running":
        # Longer than the legacy browser lock and the probe timeout combined.
        age = (datetime.now(UTC) - datetime.fromisoformat(result["reserved"])).total_seconds()
        if age > 360:
            return {
                **result,
                "state": "interrupted",
                "advice": "Run interrupted. Review the reservation before any further visits.",
            }
    return result


def supporting_lines(study, review):
    """Group unflagged cards by their unique reviewed ten-pack identity."""
    groups = {}
    for arm, (blend, sku) in TARGETS.items():
        matches = [
            item
            for item in variant_listings(study.board)
            if item["url"] == pages.TASTER
            and item["variant_url"] == URLS[arm]
            and item["sku"] == sku
            and item["blend"].casefold() == blend.casefold()
            and item["pack"] == 10
            and item["availability"] == "Order option"
            and not item["conflict"]
        ]
        if len(matches) != 1:
            continue
        support = [
            r
            for r in review["lines"]
            if r["item"] == matches[0]["id"]
            and not r["flags"]
            and r["route"] in ("Shared page", "Variant link")
            and r["url"] in (pages.TASTER, URLS[arm])
        ]
        if support:
            groups[arm] = support
    return groups


def select(study, review):
    """Choose feasible checks by distinct affected answers, then explicit picks."""
    candidates = []
    for arm, support in supporting_lines(study, review).items():
        blend, sku = TARGETS[arm]
        candidates.append(
            {
                "arm": arm,
                "expected": blend,
                "sku": sku,
                "slots": sorted({r["slot"] for r in support}),
                "picks": len({r["slot"] for r in support if r["pick"]}),
                "url": URLS[arm],
            }
        )
    candidates.sort(key=lambda x: (-len(x["slots"]), -x["picks"], x["arm"]))
    deferred = [
        {"title": idea["title"], "reason": DEFER[idea["kind"]], "slots": idea["slots"]}
        for idea in review["ideas"]
        if idea["kind"] in DEFER
    ]
    arms = [c["arm"] for c in candidates] + ["shared"] if candidates else []
    plan = {
        "version": VERSION,
        "catalogue": study.board.stamp,
        "targets": candidates,
        "arms": arms,
        "control": pages.TASTER,
        "deferred": deferred,
        "limits": LIMIT,
    }
    reason = ""
    if review["harms"] or review["excluded"]:
        reason = "Resolve incompatible recommendations or incomplete rounds before selecting a live check."
    elif not candidates:
        reason = "No supported ten-pack selector. Review the cited variant and merchant SKU first."
    elif any(
        r.get("failure") == "access" or r.get("status") in (403, 429, 503)
        for r in (study.merchant.get("landing_result") or {}).get("rows", [])
    ):
        reason = "Previous access restriction in this project. Pause public reads and arrange a merchant check."
    basis = digest([study.project, study.revision, plan, sha256(DRIVER.read_bytes()).hexdigest()])
    result = saved_result(study.merchant)
    advice = (
        reason
        or "Test the most frequently supported blend first, then the other eligible selectors and one shared control. Each URL gets a fresh session."
    )
    state = "hold" if reason else "ready"
    if result and result["basis"] == basis and not reason:
        state = result["state"]
        advice = result["advice"]
    elif result and result["state"] in ("running", "restricted", "interrupted"):
        state = "hold"
        advice = "A previous probe was restricted or interrupted. Inspect its record before further checks."
    else:
        result = None
    observation = study.merchant.get("profile_check")
    if observation and observation["basis"] != basis:
        observation = None
    return {
        **plan,
        "basis": basis,
        "state": state,
        "advice": advice,
        "result": result,
        "observation": observation,
    }


def report(study, entries):
    from ..reassessment import report as replay

    review = replay(study, entries).get("reassessment")
    if not review:
        return {
            "title": "Experiment selection",
            "answer": "Start with a frozen paired study and reviewed variant evidence.",
        }
    selection = select(study, review)
    answer = selection["advice"]
    if selection["observation"]:
        answer += " Separate same-profile observation. " + selection["observation"]["summary"]
    return {"title": "Experiment selection", "answer": answer, "probe": selection}


Blend = Literal["House", "Light", "Dark", "House Decaf", "Dark Decaf"]


class Observation(Value):
    at: AwareDatetime
    url: str
    label: Blend | None
    button: Blend | None


class ProfileCheck(Value):
    basis: str = Field(pattern=r"^[0-9a-f]{64}$")
    rows: list[Observation] = Field(min_length=2, max_length=3)


def record_profile(plan, check):
    """Supporting observations are never scored as fresh assignments."""
    if (
        not plan
        or check.basis != plan["basis"]
        or plan["state"] in {"hold", "ready", "running"}
        or plan.get("observation")
        or [r.url for r in check.rows] != [URLS[a] for a in plan["arms"]]
    ):
        raise ValueError("Expected a separate, ordered observation for the completed plan.")
    previous = None
    rows = []
    for arm, r in zip(plan["arms"], check.rows, strict=True):
        if r.at > datetime.now(UTC) or (previous and r.at <= previous):
            raise ValueError("Check the observation order and time.")
        previous = r.at
        expected = TARGETS[arm][0] if arm != "shared" else None
        visible = r.label if r.label == r.button else None
        verdict = classify(expected, visible)
        rows.append(
            {
                **r.model_dump(mode="json"),
                "arm": arm,
                "visible": visible,
                "expected": expected,
                "verdict": verdict,
            }
        )
    missed = [r["expected"] for r in rows if r["verdict"] == "mismatch"]
    summary = (
        "Possible wrong blend for "
        + ", ".join(missed)
        + ". Investigate the storefront before changing feed links."
        if missed
        else "Use these exploratory observations only to plan a fresh-session check."
    )
    return {"basis": plan["basis"], "rows": rows, "summary": summary}


def classify(expected, visible):
    if not visible:
        return "unknown"
    if not expected:
        return "control"
    return "match" if visible == expected else "mismatch"


class Reading(Value):
    product: StrictBool
    ms: int = Field(strict=True, ge=0)
    label: Blend | None
    button: Blend | None


class Visit(Value):
    arm: Literal["house", "dark", "shared"]
    url: str
    started: AwareDatetime
    status: int | None
    failure: Literal["stopped", "access", "unreadable"] | None
    retained: StrictBool
    samples: list[Reading] = Field(max_length=2)
    html: str = Field(max_length=3000000)


class Trace(Value):
    browser: str = Field(pattern=r"^\d+(\.\d+){1,4}$")
    rows: list[Visit] = Field(min_length=2, max_length=3)


def corroborated(html, arms):
    doc = pages.Document()
    doc.feed(html)
    doc.close()
    for arm in arms:
        if arm == "shared":
            continue
        blend, sku = TARGETS[arm]
        product = pages.identify(doc, "grind", sku=sku, blend=blend.split()[0])
        if (
            not product
            or str(product[0].get("productGroupID")) != landing.PLAN["offer"]["group"]
            or product[3].get("url") != URLS[arm]
        ):
            return False
    return True


def issue(row, arms):
    if row.failure == "stopped":
        return "Not attempted after access restriction"
    if row.failure == "access":
        return "Access restricted"
    if row.failure or row.status != 200:
        return "Page unavailable"
    if not row.retained:
        return "URL changed"
    if len(row.samples) != 2 or any(
        not s.product or not t - 50 <= s.ms <= t + 1000
        for s, t in zip(row.samples, (3000, 5000), strict=True)
    ):
        return "Product or sample timing unclear"
    label = row.samples[0].label
    if not label or any(s.label != label or s.button != label for s in row.samples):
        return "Blend label and highlighted option missing, unstable or inconsistent"
    if not corroborated(row.html, arms if row.arm == "shared" else [row.arm]):
        return "Product group, pack or selector could not be confirmed"
    return ""


def score(plan, raw):
    trace = Trace.model_validate(raw)
    if [r.arm for r in trace.rows] != plan["arms"]:
        raise ValueError("Unexpected probe assignments.")
    rows = []
    stopped = False
    previous = None
    for visit in trace.rows:
        if (
            visit.url != URLS[visit.arm]
            or stopped != (visit.failure == "stopped")
            or (
                stopped
                and (visit.status is not None or visit.retained or visit.html or visit.samples)
            )
            or (visit.status in (403, 429, 503) and visit.failure != "access")
        ):
            raise ValueError("Invalid URL or stop sequence.")
        if previous and (visit.started - previous.started).total_seconds() < (
            4.95 if len(previous.samples) == 2 else 0
        ):
            raise ValueError("Visits overlap.")
        previous = visit
        stopped = stopped or visit.failure == "access"
        problem = issue(visit, plan["arms"])
        visible = None if problem else visit.samples[0].label
        expected = TARGETS[visit.arm][0] if visit.arm != "shared" else None
        verdict = classify(expected, visible)
        rows.append(
            {
                **visit.model_dump(mode="json", exclude={"html"}),
                "expected": expected,
                "visible": visible,
                "verdict": verdict,
                "issue": problem,
                "digest": sha256(visit.html.encode()).hexdigest() if visit.html else "",
            }
        )
    failed = [r["expected"] for r in rows if r["verdict"] == "mismatch"]
    if stopped:
        state = "restricted"
        advice = "Access restricted. Pause collection. Arrange merchant-assisted validation and keep unobserved links unresolved."
    elif failed:
        state = "mismatch"
        advice = (
            "Wrong blend observed for "
            + ", ".join(failed)
            + ". Check storefront initialisation before promoting these links. Reproduce on a second device."
        )
    elif any(r["issue"] for r in rows):
        state = "inconclusive"
        advice = "Incomplete evidence. Resolve the failed checks before recommending a destination."
    else:
        state = "matched"
        advice = "Each tested selector displayed its intended blend once. Check the submitted merchant destinations and replicate on another device."
    return {
        "basis": plan["basis"],
        "state": state,
        "advice": advice,
        "browser": trace.browser,
        "rows": rows,
    }


def execute(plan):
    try:
        with landing.LOCK:
            output = subprocess.run(
                ["node", str(DRIVER)],
                input=json.dumps(plan["arms"]),
                text=True,
                capture_output=True,
                check=True,
                timeout=100,
                env={
                    k: os.environ[k]
                    for k in ("HOME", "PATH", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH")
                    if k in os.environ
                },
            )
            return score(plan, json.loads(output.stdout))
    except (
        ValueError,
        KeyError,
        RecursionError,
        AssertionError,
        OSError,
        subprocess.SubprocessError,
    ):
        return {
            "basis": plan["basis"],
            "state": "interrupted",
            "advice": "Probe interrupted or invalid. Check the browser installation and trace before any new run.",
            "rows": [],
        }

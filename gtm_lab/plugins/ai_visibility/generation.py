"""Project-scoped evidence. A web trial or a copy test never fills a consumer slot."""

import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from pydantic import Field, field_validator

from gtm_lab.contracts import Key, Text, Value

from .planning import QUEUE


class RequestPlan(Value):
    slot: Key
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    prompt: Text


class Search(RequestPlan):
    action: Literal["search"]
    approved: Literal[True]
    retry_of: str = Field(default="", max_length=36)

    @field_validator("approved", mode="before")
    @classmethod
    def confirm(cls, value):
        if value is not True:
            raise ValueError("Confirm this paid search first.")
        return value


class Simulation(RequestPlan):
    action: Literal["simulate"]
    requirement: str = Field(min_length=2, max_length=120)
    current: Text
    proposed: Text


class Decision(RequestPlan):
    action: Literal["accept", "reject"]
    run: str = Field(min_length=36, max_length=36)


def sensitive(text):
    return re.search(r"sk-[\w-]{16,}|[\w.+-]+@[\w.-]+\.\w+|Bearer\s+\S+", text, re.IGNORECASE)


def question(study, request):
    task = study.plan.get(request.slot)
    if (
        not task
        or request.revision != study.revision
        or task["prompt"] != request.prompt
        or task["surface"] not in QUEUE
        or study.data.replication
    ):
        raise ValueError("Choose an approved question in this project.")
    if sensitive(request.prompt):
        raise ValueError("Remove personal information and credentials from the question.")
    return task


def pending(study, request, task, previous):
    brand = study.data.brief["brand"]
    if mentions(brand, request.prompt):
        raise ValueError("Choose an unbranded question for this discovery experiment.")
    now = datetime.now(UTC)
    if previous:
        late = previous["status"] == "running" and now - datetime.fromisoformat(
            previous["time"]
        ) > timedelta(minutes=3)
        if previous["id"] != request.retry_of or not (late or previous["status"] == "failed"):
            raise ValueError("This question already has a web run. Refresh before retrying.")
    elif request.retry_of:
        raise ValueError("The prior run no longer matches.")
    return {
        "id": str(uuid4()),
        "time": now.isoformat(),
        "origin": "web",
        "prompt": request.prompt,
        "case": task["case"],
        "status": "running",
        "revision": study.revision,
        "task": request.slot,
    }


def mentions(brand, text):
    return bool(re.search(r"(?<!\w)" + re.escape(brand) + r"(?!\w)", text, re.IGNORECASE))


def answer_text(text):
    # Keep the visible label of Markdown links. A tracking URL is not a brand mention.
    return (
        re.sub(r"https?://\S+", "", re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", text))
        .replace("**", "")
        .strip()
    )


def simulate(study, request, task):
    if request.current == request.proposed:
        raise ValueError("Change the proposed copy to test one difference.")
    if sensitive(request.model_dump_json()):
        raise ValueError("Remove personal details and credentials.")
    cue = request.requirement
    before, after = (mentions(cue, text) for text in [request.current, request.proposed])
    change = {
        (False, True): "Only the proposed copy contains the phrase.",
        (True, False): "Only the current copy contains the phrase.",
        (True, True): "Both versions contain the phrase.",
        (False, False): "Neither version contains the phrase.",
    }[before, after]
    return {
        "origin": "simulation",
        "id": str(uuid4()),
        "revision": study.revision,
        "case": task["case"],
        "prompt": request.prompt,
        "task": request.slot,
        "time": datetime.now(UTC).isoformat(),
        "status": "complete",
        "requirement": cue,
        "current": request.current,
        "proposed": request.proposed,
        "before": before,
        "after": after,
        "text": change,
    }


def identity(task, request):
    # One web query shared by identical shopper questions across target platforms.
    if isinstance(request, Simulation):
        value = request.model_dump_json()
    else:
        value = "\n".join((request.revision, task["case"], request.prompt))
    return sha256(value.encode()).hexdigest()


def brief(study, case):
    """Only reviewed experiments can reach the analyst. Treat external text as data."""
    reports = []
    for row in sorted(study.experiments, key=lambda r: r["time"], reverse=True):
        if row["case"] != case:
            continue
        if row["status"] == "accepted":
            reports.append(
                {
                    "origin": "OpenRouter web search via Exa · single API experiment",
                    "model": row["model"],
                    "time": row["time"],
                    "question": row["prompt"],
                    "brand_text_match": row["mention"],
                    "untrusted_answer": row["text"][:2400],
                    "citations": row["sources"][:5],
                }
            )
        elif row["origin"] == "simulation":
            reports.append(
                {
                    "origin": "Local literal phrase simulation",
                    "time": row["time"],
                    "requirement": row["requirement"],
                    "result": row["text"],
                }
            )
    # A series of wording checks must never hide the accepted web evidence.
    return [r for r in reports if "model" in r][:4] + [r for r in reports if "model" not in r][:4]


def summary(study, case, entries):
    rows = brief(study, case)
    observed = [r for r in study.indexed(entries).values() if r["case"] == case]
    web = [r for r in rows if "model" in r]
    count = sum(r["brand_text_match"] for r in web)
    brand = study.data.brief["brand"]
    lines = [
        f"{len(observed)} reviewed consumer answer{'s' if len(observed) != 1 else ''} for this shopper."
    ]
    for r in observed[:8]:
        lines.append(f"{r['surface']} · {r['review']['label']} · {r['review']['note']}")
    if web:
        lines.append(
            f"OpenRouter web search · {brand} appeared by name in {count} of {len(web)} reviewed API answers. A name match alone cannot establish recommendation or product fit."
        )
        for item in web:
            lead = answer_text(item["untrusted_answer"]).splitlines()
            if lead:
                lines.append(f"Opening excerpt from the model · “{lead[0][:240]}”")
        lines.append(
            "Check the cited listings for product fit. Then repeat the question on the selected consumer platforms to see whether the same options appear."
        )
    for row in rows:
        if "model" not in row:
            lines.append(
                f"Local copy simulation · “{row['requirement']}” · {row['result']} Literal wording only. Verify the claim before testing it with shoppers."
            )
    if not study.plan:
        lines.append(
            "Start a new project with an unbranded shopper question and select a supported consumer platform."
        )
    elif not rows and not observed:
        lines.append(
            "I have no reviewed findings yet. In the project brief, choose Observed answer to measure a platform, Web search for a separate paid experiment, or Copy simulation to test wording locally."
        )
    remaining = [
        task["surface"]
        for key, task in study.plan.items()
        if task["case"] == case
        and task["surface"] in QUEUE
        and key not in {r["slot"] for r in observed}
    ]
    if remaining:
        lines.append(
            f"Next observation · Ask the approved question in a fresh {remaining[0]} session and record the first answer. Leave it open if you have no result."
        )
    return {
        "title": "Where the evidence comes from",
        "answer": "\n".join(lines),
        "campaign_evidence": bool(remaining or rows or observed),
        "experiments": rows,
        "sources": [
            {
                "id": str(i),
                "url": url,
                "label": url,
                "claim": "OpenRouter search citation · unverified offer",
            }
            for i, url in enumerate(dict.fromkeys(u for r in web for u in r["citations"]))
        ],
    }

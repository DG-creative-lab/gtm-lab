"""Project-scoped evidence. A web trial or a copy test never fills a consumer slot."""

import json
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


def approved_question(study, slot, revision):
    task = study.plan.get(slot)
    if (
        not task
        or revision != study.revision
        or task["surface"] not in QUEUE
        or study.data.replication
    ):
        raise ValueError("Choose an approved question in this project.")
    if sensitive(task["prompt"]):
        raise ValueError("Remove personal information and credentials from the question.")
    return task


def question(study, request):
    task = approved_question(study, request.slot, request.revision)
    if task["prompt"] != request.prompt:
        raise ValueError("Choose an approved question in this project.")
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
    # A link destination can contain balanced parentheses. Only its label is visible.
    parts = []
    start = 0
    for match in re.finditer(r"\[([^\]\r\n]+)\]\(https?://", text):
        if match.start() < start:
            continue
        end, depth = match.end(), 1
        while end < len(text) and text[end] not in "\r\n" and depth:
            if text[end] == "\\" and end + 1 < len(text):
                end += 2
                continue
            depth += (text[end] == "(") - (text[end] == ")")
            end += 1
        if not depth:
            parts.extend((text[start : match.start()], match[1]))
            start = end
    parts.append(text[start:])
    return re.sub(r"https?://\S+", "", "".join(parts)).replace("**", "").strip()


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


def simulation_key(row):
    fields = ("revision", "case", "prompt", "requirement", "current", "proposed")
    value = json.dumps(["simulation", *(row[k] for k in fields)], ensure_ascii=False)
    return sha256(value.encode()).hexdigest()


def trial_key(row):
    return simulation_key(row) if row["origin"] == "simulation" else row["key"]


def unique_experiments(rows):
    # Older saves used a platform slot in the simulation key. Keep their earliest equivalent result.
    distinct = {}
    for row in sorted(rows, key=lambda r: (r["time"], r["id"])):
        distinct.setdefault(trial_key(row), row)
    return list(distinct.values())


def identity(task, request):
    if isinstance(request, Simulation):
        return simulation_key({**request.model_dump(), "case": task["case"]})
    value = "\n".join((request.revision, task["case"], request.prompt))
    return sha256(value.encode()).hexdigest()


def brief(experiments):
    """Only reviewed experiments can reach the analyst. Treat external text as data."""
    reports = []
    for row in sorted(experiments, key=lambda r: r["time"], reverse=True):
        if row["origin"] == "web" and row["status"] == "accepted":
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
                    "question": row["prompt"],
                    "requirement": row["requirement"],
                    "result": row["text"],
                }
            )
    # A series of wording checks must never hide the accepted web evidence.
    return [r for r in reports if "model" in r][:4] + [r for r in reports if "model" not in r][:4]


def summary(study, case, entries, prompt=None):
    experiments = [
        r
        for r in study.experiments
        if r["case"] == case and (prompt is None or r["prompt"] == prompt)
    ]
    rows = brief(experiments)
    observed = [
        r
        for r in study.indexed(entries).values()
        if r["case"] == case and (prompt is None or r["prompt"] == prompt)
    ]
    web = [r for r in rows if "model" in r]
    accepted = [r for r in experiments if r["origin"] == "web" and r["status"] == "accepted"]
    count = sum(r["mention"] for r in accepted)
    brand = study.data.brief["brand"]
    scope = "this question" if prompt is not None else "this shopper"
    lines = [f"Approved question · {prompt}"] if prompt is not None else []
    lines.append(
        f"{len(observed)} reviewed consumer answer{'s' if len(observed) != 1 else ''} for {scope}."
    )
    for r in observed[:8]:
        question_label = f" · {r['prompt']}" if prompt is None else ""
        lines.append(
            f"{r['surface']}{question_label} · {r['review']['label']} · {r['review']['note']}"
        )
    if web:
        lines.append(
            f"OpenRouter web search · {brand} appeared by name in {count} of {len(accepted)} reviewed API answers. A name match alone cannot establish recommendation or product fit."
        )
        for item in web:
            if prompt is None:
                lines.append(f"Web experiment question · {item['question']}")
            lead = answer_text(item["untrusted_answer"]).splitlines()
            if lead:
                lines.append(f"Opening excerpt from the model · “{lead[0][:240]}”")
        lines.append(
            "Check the cited listings for product fit. Then repeat the question on the selected consumer platforms to see whether the same options appear."
        )
    for row in rows:
        if "model" not in row:
            question_label = f" · {row['question']}" if prompt is None else ""
            lines.append(
                f"Local copy simulation{question_label} · “{row['requirement']}” · {row['result']} Literal wording only. Verify the claim before testing it with shoppers."
            )
    if not study.plan:
        lines.append(
            "Start a new project with an unbranded shopper question and select a supported consumer platform."
        )
    elif not rows and not observed:
        lines.append(
            "I have no reviewed findings yet. In the project brief, choose Observed answer to measure a platform, Web search for a separate paid experiment, or Copy simulation to test wording locally."
        )
    from .investigation import narrative, review

    investigations = sorted(
        (r for r in accepted if r.get("investigation", {}).get("status") == "complete"),
        key=lambda r: (r["time"], r["id"]),
        reverse=True,
    )[:2]
    listing_sources = []
    for i, row in enumerate(investigations, 1):
        report = review(row)["investigation"]
        prefix = f"I{i}/"
        heading = f"Investigation I{i}"
        if prompt is None:
            heading += f" · {row['prompt']}"
        lines.extend((heading, narrative(report, source_prefix=prefix)))
        listing_sources.extend(
            {
                "id": report["id"] + page["id"],
                "url": page["url"],
                "label": prefix + page["id"] + " · " + page["title"],
                "claim": "Direct read · " + page["time"],
            }
            for page in report["pages"]
            if page["status"] == "read"
        )
    if accepted and not investigations:
        lines.append(
            "Open campaign evidence to investigate the cited offers and design a test. This requires separate approval."
        )
    remaining = [
        task
        for key, task in study.plan.items()
        if task["case"] == case
        and (prompt is None or task["prompt"] == prompt)
        and task["surface"] in QUEUE
        and key not in {r["slot"] for r in observed}
    ]
    if remaining:
        task = remaining[0]
        lines.append(
            f"Next observation · Ask “{task['prompt']}” in a fresh {task['surface']} session and record the first answer. Leave it open if you have no result."
        )
    return {
        "title": "Where the evidence comes from",
        "answer": "\n".join(lines),
        "campaign_evidence": bool(remaining or rows or observed),
        "experiments": rows,
        "sources": [
            {
                "id": f"web-search-{i}",
                "url": url,
                "label": url,
                "claim": "OpenRouter search citation · unverified offer",
            }
            for i, url in enumerate(dict.fromkeys(u for r in web for u in r["citations"]))
        ]
        + listing_sources,
    }

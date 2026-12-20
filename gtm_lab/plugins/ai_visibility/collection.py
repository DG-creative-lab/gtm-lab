"""Shopper prompts and operator-reviewed observations. No model or browser calls."""

import re
from datetime import UTC, datetime
from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from gtm_lab.contracts import Name, Text, Value

from .commerce.links import links
from .discovery import canonical, supported
from .domain.observation import Capture, Review
from .identity import listings
from .pilots.grind import SCENARIOS
from .pilots.grind_tasks import exploratory_tasks
from .pilots.pod_identity import EXCERPT, eligible, match

DOTS = "ChatGPT Dots"
OVERVIEW = "Google AI Overviews"
MODE = "Google AI Mode"
GUIDANCE = {
    "ChatGPT Search": "Use a fresh temporary chat with Search enabled. Record the actual model, memory settings and any visible search activity.",
    "Meta Muse": "Use an authorised research account. Record the task sequence, visible memory and connectors. Stop before sign-in, basket or purchase actions.",
    DOTS: "Disclose this private research first and wait for permission. Use one fictional task. Exclude personal history, names and connected accounts.",
    MODE: "Use a fresh AI Mode session in the approved market. Save the full first response, product links and any sponsored items.",
    OVERVIEW: "Use Google Search in the approved market. Record the panel itself separately from the ordinary search results.",
}


def tasks(study):
    """Approved prompts never change. Generated prompts have their own observation IDs."""
    b = study.data.brief
    result = {}
    for key, slot in study.plan.items():
        profile = study.data.profiles[slot["case"]]
        result[key] = {
            **slot,
            "label": profile.label,
            "fit": profile.expected,
            "track": "Planned",
            "guidance": GUIDANCE.get(slot["surface"], "Record the actual session and settings."),
        }
    if supported(b):
        result.update(exploratory_tasks(study, SCENARIOS, GUIDANCE))
    return result


class Line(Value):
    quote: str = Field(min_length=1, max_length=1200)
    role: Literal["Unclassified", "Recommended", "Mention", "Excluded", "Sponsored", "Citation"] = (
        "Unclassified"
    )
    rank: int | None = Field(default=None, ge=1, le=30, strict=True)
    pick: StrictBool = False
    link: str = Field(default="", max_length=1500)
    purchase_terms: Literal["One-off", "Subscription only", "Unclear"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def validate_line(self):
        if self.link:
            canonical(self.link)
        if self.role != "Recommended" and (
            self.rank is not None or self.pick or self.purchase_terms
        ):
            raise ValueError(
                "Only organic recommendations can have a rank, first pick or purchase terms."
            )
        return self


def suggest(text, items, brand):
    results = []
    seen = set()
    for part in re.split(r"[\r\n]+|(?<=[.!?])\s+(?=[A-Z0-9])", text):
        part = part.strip()
        if not part:
            continue
        if not EXCERPT.search(part) or part[:1200] in seen:
            continue
        seen.add(part[:1200])
        line = Line(quote=part[:1200])
        results.append({**line.model_dump(), "result": match(line, items, brand=brand)})
        if len(results) == 12:
            break
    return results


class Preview(Value):
    task: Name
    prompt: Text
    text: str = Field(min_length=1, max_length=32000)
    sources: list[str] = Field(default_factory=list, max_length=40)
    lines: list[Line] | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def clean(self):
        for link in self.sources:
            if len(link) > 1500:
                raise ValueError("Shorten the source URL.")
            canonical(link)
        if re.search(
            r"sk-[a-zA-Z0-9_-]{20,}|(?:api_key|access_token|page_token)=",
            self.model_dump_json(),
            re.IGNORECASE,
        ):
            raise ValueError("Remove account credentials and transient links.")
        return self


class Conditions(Value):
    session: Literal["signed in", "signed out", "unknown"]
    settings: Literal["matched", "changed", "unknown"]


class Submission(Preview):
    conditions: Conditions | None = None
    lines: list[Line] = Field(max_length=30)
    observed_at: AwareDatetime
    setup: str = Field(min_length=1, max_length=500)
    review: Review
    revision: str
    confirmed: StrictBool
    consent: StrictBool = False


def analyse(study, data):
    task = tasks(study).get(data.task)
    if not task or task["prompt"] != data.prompt:
        raise ValueError("Select the original question from this project.")
    items = listings(study.board)
    if data.lines is None:
        return suggest(data.text, items, study.data.brief["brand"])
    ranks = set()
    picks = 0
    found = []
    seen = set()
    for line in data.lines:
        if line.quote not in data.text:
            raise ValueError("Use an exact excerpt from the answer or product card.")
        if line.link and line.link not in data.sources and line.link not in links(data.text):
            raise ValueError("Use a destination shown in the answer or its source list.")
        if line.rank and line.rank in ranks:
            raise ValueError("Use a different position for each organic recommendation.")
        if line.rank:
            ranks.add(line.rank)
        if line.quote in seen:
            raise ValueError("Remove duplicate excerpts.")
        seen.add(line.quote)
        picks += int(line.pick)
        found.append(
            {**line.model_dump(), "result": match(line, items, brand=study.data.brief["brand"])}
        )
    if picks > 1:
        raise ValueError("Only one explicit first pick is allowed.")
    return found


def record(study, data):
    if not data.confirmed or data.observed_at > datetime.now(UTC):
        raise ValueError("Confirm a genuine, redacted first answer and its observation time.")
    if data.revision != study.board.stamp:
        raise ValueError("The catalogue changed. Reload and check the matches.")
    lines = analyse(study, data)
    task = tasks(study)[data.task]
    if task["surface"] == DOTS and not data.consent:
        raise ValueError("Obtain permission and acknowledgement before using a personal assistant.")
    if any(row["role"] == "Unclassified" for row in lines):
        raise ValueError("Classify or remove each proposed excerpt.")
    label = data.review.label
    if label == "absent" and (
        re.search(
            r"(?<!\w)" + re.escape(study.data.brief["brand"]) + r"(?!\w)", data.text, re.IGNORECASE
        )
        or any(m["result"]["state"] != "Outside catalogue" for m in lines)
    ):
        raise ValueError(f"The answer names {study.data.brief['brand']}. Check the finding.")
    if label in ("verified", "incompatible", "excluded"):
        role = "Excluded" if label == "excluded" else "Recommended"
        if not any(
            r["role"] == role
            and (role == "Excluded" or (r["rank"] or 99) <= 3)
            and r["result"]["state"]
            in {"Barcode match", "Listing match", "Listing only", "Candidate", "Family only"}
            and (label != "verified" or eligible(r, study.data.brief, task, data.review.source))
            for r in lines
        ):
            raise ValueError(
                "This finding needs supporting product evidence in the answer. For verification, use a top-three matched product, its reviewed offer URL and a pack, price and purchase terms that fit the task. For a one-off purchase, confirm the recommendation supports it and use the reviewed one-off price for budget checks."
            )
    if (
        label == "verified"
        and task["fit"] != "Fits"
        or label in ("incompatible", "excluded")
        and task["fit"] != "No fit"
    ):
        raise ValueError("Check the shopper and expected machine fit.")
    if data.task in study.plan and task["surface"] not in (DOTS, OVERVIEW):
        protocol = study.data.replication
        if protocol and (not data.conditions or data.observed_at <= protocol.frozen_at):
            raise ValueError("Record the actual conditions and a time after the study was frozen.")
        row = study.review(
            Capture(
                slot=data.task,
                **data.model_dump(include={"prompt", "text", "observed_at", "setup", "review"}),
            )
        )
        if protocol:
            row["conditions"] = data.conditions.model_dump()
    else:
        row = {
            **task,
            **data.model_dump(mode="json", include={"text", "observed_at", "setup", "review"}),
            "origin": "exploration",
            "slot": "field:" + data.task,
            "revision": study.revision,
        }
    if task["track"] == "Validation":
        from . import candidates, validation

        if data.task in candidates.experiments():
            wave = candidates.frozen()
            candidates.check_time(wave, data.observed_at)
        else:
            wave = validation.frozen()
            validation.check_time(data.observed_at)
        validation.cards(lines)
        row.update(origin="validation", forecast=wave["digest"])
    return {
        **row,
        "task": data.task,
        "sources": data.sources,
        "matches": lines,
        "catalogue": study.board.stamp,
        "consent": data.consent,
    }


def query_report(study):
    prompts = tasks(study)
    generated = {k: v for k, v in prompts.items() if v["track"] not in ("Planned", "Validation")}
    if not generated:
        return {
            "title": "Shopper questions",
            "answer": "Use this exact question across the approved platforms. Record each first answer separately."
            if prompts
            else "Approve an unbranded question in the campaign planner to start collecting.",
            "queries": {v["surface"] + " · " + k: v["prompt"] for k, v in prompts.items()},
            **({"response_task": next(iter(prompts))} if prompts else {}),
        }
    questions = {}
    for task in generated.values():
        label = task["surface"] if task["surface"] in (DOTS, OVERVIEW) else "Shopping assistant"
        questions[label + " · " + task["label"]] = task["prompt"]
    surfaces = ", ".join(dict.fromkeys(t["surface"] for t in generated.values()))
    return {
        "title": "Shopper questions",
        "answer": f"{len(generated)} exploratory tasks across {surfaces}. Compare matched shopper needs separately from the approved baseline. Use disclosure and permission first for any personal case.",
        "queries": questions,
        "response_task": next(iter(generated)),
    }


def feedback_sources(feedback):
    return [
        {
            "id": str(i),
            "label": item["label"],
            "url": item["url"],
            "claim": item["stage"]
            + " · "
            + str(len(item["uses"]))
            + " linked excerpts. See Digital coverage for evidence.",
        }
        for i, item in enumerate(feedback["links"], 1)
    ]


def response_report(study, entries, feedback):
    reviewed = [r for r in study.indexed(entries).values() if "matches" in r]
    trials = [
        r
        for r in entries
        if r["origin"] == "exploration"
        and r["surface"] != DOTS
        and r.get("revision") == study.revision
    ]
    providers = sum(r["origin"] == "serpapi" for r in entries)
    summary = []
    changes = []
    for r in reviewed + trials:
        track = "Planned" if r["origin"] == "operator" else "Exploratory"
        label = study.data.profiles[r["case"]].label if track == "Planned" else r["label"]
        context = f"{track} · {r['slot']} · {r['surface']} · {label} · {r['review']['label']}"
        if not r["matches"]:
            summary.append(context + " · No classified product excerpts")
        current = feedback["current"].get(r["slot"], [])
        for i, m in enumerate(r["matches"]):
            result = current[i] if current else m["result"]
            candidates = result["candidates"]
            change = (
                "" if result["state"] == m["result"]["state"] else " → " + result["state"] + " now"
            )
            offers = ", ".join(
                f"{c['label']} {c['blend']} {c['pack'] or '?'} pods"
                + (" · " + c["sku"] if c.get("sku") else "")
                for c in candidates
            )
            if change:
                changes.append(
                    f"{r['surface']} · {label} · {m['role']}"
                    + (f" #{m['rank']}" if m["rank"] else "")
                    + f" · {m['result']['state']}{change}"
                    + (" · " + offers if offers else "")
                )
            summary.append(
                f"{context} · {m['role']} · rank {m['rank'] or '—'} · {m['result']['state']}{change}"
                + (" · First pick" if m["pick"] else "")
                + (" · " + offers if offers else "")
            )
    return {
        "title": "Reviewed response matches",
        "answer": f"{len(reviewed)} planned answers with reviewed product analysis. The project also has {len(trials)} non-personal exploratory answers and {providers} provider samples. Personal cases and provider results are excluded from the matches below. "
        + (
            "The catalogue changed product identification only. Ranks and findings remain as recorded.\n"
            + "\n".join(changes[:6])
            + "\n"
            if changes
            else ""
        )
        + ("Showing the first 50 entries. " if len(summary) > 50 else "")
        + (
            "Open AI responses for original evidence."
            if summary
            else "No reviewed product evidence to report yet."
        ),
        "matches": summary[:50],
        "sources": feedback_sources(feedback),
    }


class GoogleRequest(Value):
    task: Name
    prompt: Text
    raw: str = Field(default="", max_length=2000000)
    live: StrictBool = False


class Miss(Value):
    task: Name
    prompt: Text
    reason: Literal[
        "Access blocked", "No AI panel", "Unavailable", "Contaminated session", "Partial answer"
    ]
    setup: str = Field(min_length=1, max_length=500)


def missed(study, task_id, task, data):
    if re.search(
        r"sk-[a-zA-Z0-9_-]{20,}|(?:api_key|access_token|page_token)=", data.setup, re.IGNORECASE
    ):
        raise ValueError("Remove credentials from your session notes.")
    if data.reason == "No AI panel" and task["surface"] != OVERVIEW:
        raise ValueError("Only an Overview search can have no panel.")
    return {
        "origin": "missing",
        "surface": task["surface"],
        "prompt": task["prompt"],
        "observed_at": datetime.now(UTC).isoformat(),
        "setup": data.setup,
        "slot": "missing:" + task_id + ":" + data.reason,
        "task": task_id,
        "reason": data.reason,
        "revision": study.revision,
        "text": "",
        "review": "unscored",
    }

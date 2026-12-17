"""Frozen Grind landing diagnostic. Collection is explicit, analysis is offline."""

import argparse
import json
import os
import subprocess
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Literal

from pydantic import AwareDatetime, Field

from gtm_lab.contracts import Value

from .. import merchant_pages as pages

DRIVER = Path(__file__).resolve().parents[4] / "frontend/landing.mjs"
ARCHIVE = "feec6955d06da44f24c87c57376ef6a63dc27b332f0b591810b4ecf4b388f45e"
PLAN = {
    "version": "grind-landing-v2",
    "urls": {"grind": pages.TASTER, "variant": pages.HOUSE},
    "sessions": ["AB", "BA", "BA", "AB"],
    "samples_ms": [3000, 5000],
    "context": {
        "locale": "en-GB",
        "timezoneId": "Europe/London",
        "viewport": {"width": 1280, "height": 900},
    },
    "offer": {
        "sku": "PODTRIAL-D",
        "group": "6925611401273",
        "price": "4.75",
        "currency": "GBP",
        "stock": "in_stock",
        "link": pages.HOUSE,
    },
}
LOCK = Lock()
Blend = Literal["House", "House Decaf"]


def fingerprint():
    return sha256(json.dumps(PLAN, sort_keys=True).encode() + DRIVER.read_bytes()).hexdigest()


class Sample(Value):
    ms: int = Field(ge=0)
    product: bool
    label: Blend | None
    button: Blend | None


class Evidence(Value):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    offer_matches: bool
    buy: Literal[
        "House · PODTRIAL-H",
        "House Decaf · PODTRIAL-D",
        "Other variant",
        "Unresolved",
        "Not observed",
    ]


class Visit(Value):
    session: int
    position: int
    arm: Literal["grind", "variant"]
    url: str
    started: AwareDatetime
    status: int | None
    retained: str | None
    failure: Literal["timeout", "browser", "access", "stopped"] | None
    samples: list[Sample] = Field(max_length=2)
    evidence: Evidence | None


class Trace(Value):
    protocol: str
    browser: str = Field(pattern=r"^\d+(\.\d+){1,4}$")
    rows: list[Visit] = Field(min_length=8, max_length=8)


def extract(arm, html):
    if not html:
        return None
    try:
        page = pages.inspect(arm, html)
    except (AssertionError, ValueError, RecursionError):
        return None
    return {
        "digest": page["digest"],
        "offer_matches": all(page.get(k) == v for k, v in PLAN["offer"].items()),
        "buy": page.get("buy", "Unresolved"),
    }


def problem(row):
    if row.failure == "stopped":
        return "Not attempted after access restriction"
    if row.status == 429:
        return "Rate limited (429)"
    if row.failure == "access":
        return "Access restricted"
    if row.failure or row.status != 200:
        return row.failure or "Page unavailable"
    if row.retained != row.url:
        return "URL changed"
    if not row.evidence or not row.evidence.offer_matches:
        return "Check product, price or stock"
    if len(row.samples) != 2 or any(
        not s.product or not target - 50 <= s.ms <= target + 1000
        for s, target in zip(row.samples, PLAN["samples_ms"], strict=True)
    ):
        return "Check timing or product copy"
    blend = row.samples[0].label
    if not blend or any(s.label != blend or s.button != blend for s in row.samples):
        return "Selection unclear or unstable"
    return None


DECISIONS = {
    "inconclusive": (
        "Fresh visits inconclusive",
        "Resolve the failed checks and repeat the full protocol.",
    ),
    "incomplete": (
        "Repeat visits inconclusive",
        "Repeat the session check before making a recommendation.",
    ),
    "mixed": (
        "Fresh selections varied",
        "Check timing and reproduce the variation before changing any link.",
    ),
    "mismatch": (
        "Selector opened regular House",
        "Inspect the storefront’s blend selection before testing a feed change.",
    ),
    "returning": (
        "Selection changed on a repeat visit",
        "Investigate session persistence and navigation order. Repeat with independent devices.",
    ),
    "both": (
        "Both links opened House Decaf",
        "Deprioritise the landing check and investigate the cited destination.",
    ),
    "selector": (
        "Only the selector opened House Decaf",
        "Check the submitted URL and repeat on other devices before proposing a destination test.",
    ),
}


def analyse(raw, *, archived=False):
    trace = Trace.model_validate(raw)
    if trace.protocol != (ARCHIVE if archived else fingerprint()):
        raise ValueError("Unexpected landing protocol or driver.")
    rows = []
    schedule = [
        (i, j, "grind" if letter == "A" else "variant")
        for i, order in enumerate(PLAN["sessions"], 1)
        for j, letter in enumerate(order, 1)
    ]
    stopped = False
    previous_visit = None
    for visit, assignment in zip(trace.rows, schedule, strict=True):
        if (
            (visit.session, visit.position, visit.arm) != assignment
            or visit.url != PLAN["urls"][visit.arm]
            or visit.retained not in (*PLAN["urls"].values(), None)
            or (
                previous_visit
                and (visit.started - previous_visit.started).total_seconds()
                < (4.95 if not problem(previous_visit) else 0)
            )
            or not 0 <= (visit.started - trace.rows[0].started).total_seconds() <= 210
        ):
            raise ValueError("Visits do not match the frozen assignment.")
        if not archived:
            if (visit.failure == "stopped") != stopped or (
                stopped
                and (visit.status is not None or visit.samples or visit.evidence or visit.retained)
            ):
                raise ValueError("Invalid stop sequence.")
            stopped = stopped or visit.failure == "access" or visit.status in {403, 429, 503}
        reason = problem(visit)
        if visit.position == 2 and rows[-1]["issue"]:
            reason = reason or "First visit unresolved"
        rows.append(
            {
                **visit.model_dump(mode="json"),
                "issue": reason,
                "visible": None if reason else visit.samples[0].label,
            }
        )
        previous_visit = visit
    totals = {}
    for position, kind in enumerate(("fresh", "returning"), 1):
        totals[kind] = {}
        for arm in PLAN["urls"]:
            values = [r["visible"] for r in rows if r["position"] == position and r["arm"] == arm]
            totals[kind][arm] = {
                "correct": values.count("House Decaf"),
                "assigned": len(values),
                "unknown": values.count(None),
            }
    fresh = totals["fresh"]
    returning = totals["returning"]
    if any(a["unknown"] for a in fresh.values()):
        decision = "inconclusive"
    elif any(a["correct"] == 1 for a in fresh.values()):
        decision = "mixed"
    elif fresh["variant"]["correct"] == 0:
        decision = "mismatch"
    elif any(a["unknown"] for a in returning.values()):
        decision = "incomplete"
    elif returning != fresh:
        decision = "returning"
    else:
        decision = "both" if fresh["grind"]["correct"] else "selector"
    title, next_step = DECISIONS[decision]
    if any(r["status"] == 429 or r["failure"] == "access" for r in rows):
        next_step = "Pause collection. Check access with the merchant before a new run. Keep the current destination unchanged."
    return {
        "protocol": trace.protocol,
        "version": "grind-landing-v1" if archived else PLAN["version"],
        "browser": trace.browser,
        "rows": rows,
        "totals": totals,
        "decision": decision,
        "title": title,
        "next": next_step,
    }


def collect():
    if not LOCK.acquire(blocking=False):
        raise ValueError("A landing experiment is already running.")
    try:
        protocol = fingerprint()
        output = subprocess.run(
            ["node", str(DRIVER)],
            input=json.dumps(PLAN),
            capture_output=True,
            env={
                k: os.environ[k]
                for k in ("HOME", "PATH", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH")
                if k in os.environ
            },
            text=True,
            check=True,
            timeout=210,
        )
        data = json.loads(output.stdout)
        for row in data["rows"]:
            row["evidence"] = extract(row["arm"], row.pop("html"))
        data["protocol"] = protocol
        analyse(data)
        return data
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
        raise ValueError(
            "Landing run interrupted. Check Node and the pinned Playwright Chromium installation. No result applied."
        ) from error
    finally:
        LOCK.release()


def summary(result):
    parts = []
    for kind, arms in result["totals"].items():
        counts = ", ".join(
            f"{'shared' if arm == 'grind' else 'selector'} {a['correct']}/{a['assigned']} ({a['unknown']} unknown)"
            for arm, a in arms.items()
        )
        parts.append(f"{kind} visits showing House Decaf · {counts}")
    date = result["rows"][0]["started"][:10]
    return f"{date} · {result['title']}. " + ". ".join(parts) + ". " + result["next"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-public-reads", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.output.open("x") as target:
        json.dump(collect(), target, indent=2)
        target.write("\n")

"""Synthetic and sealed traces only. No merchant access."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from evaluations import landing as study
from gtm_lab.plugins.ai_visibility import hypotheses, merchant
from gtm_lab.plugins.ai_visibility.experiments import landing
from gtm_lab.plugins.ai_visibility.merchant_pages import HOUSE, TASTER


def trace():
    rows = []
    for i, order in enumerate(("AB", "BA", "BA", "AB"), 1):
        for j, letter in enumerate(order, 1):
            url, arm, blend = (
                (TASTER, "grind", "House") if letter == "A" else (HOUSE, "variant", "House Decaf")
            )
            rows.append(
                {
                    "session": i,
                    "position": j,
                    "arm": arm,
                    "url": url,
                    "retained": url,
                    "status": 200,
                    "started": (
                        datetime(2026, 12, 17, tzinfo=UTC) + timedelta(seconds=6 * len(rows))
                    ).isoformat(),
                    "samples": [
                        {"ms": ms, "label": blend, "button": blend, "product": True}
                        for ms in (3000, 5000)
                    ],
                    "failure": None,
                    "evidence": {
                        "digest": "b" * 64,
                        "offer_matches": True,
                        "buy": "House Decaf · PODTRIAL-D",
                    },
                }
            )
    return {"rows": rows, "browser": "123.1", "protocol": landing.fingerprint()}


def change(row, blend):
    for s in row["samples"]:
        s.update(label=blend, button=blend)


@pytest.mark.parametrize(
    "expected", ["selector", "both", "mismatch", "returning", "mixed", "incomplete"]
)
def test_decisions(expected):
    run = trace()
    rows = run["rows"]
    if expected in {"both", "mismatch"}:
        for r in rows:
            change(r, "House" if expected == "mismatch" else "House Decaf")
    if expected == "mixed":
        change(rows[2], "House")
    if expected == "returning":
        change(rows[1], "House")
    if expected == "incomplete":
        rows[1]["status"] = 500
    result = landing.analyse(run)
    assert result["decision"] == expected
    if expected == "mismatch":
        assert result["totals"]["fresh"]["variant"]["correct"] == 0
        assert all(r["visible"] == "House" for r in result["rows"])


@pytest.mark.parametrize(
    "fault", ["label", "timing", "copy", "button", "offer", "url", "timeout", "missing"]
)
def test_failed_or_ambiguous_visits_are_unknown(fault):
    run = trace()
    r = run["rows"][2]
    if fault == "label":
        r["samples"][1]["label"] = None
    if fault == "timing":
        r["samples"][0]["ms"] = 4850
    if fault == "copy":
        r["samples"][1]["product"] = False
    if fault == "button":
        r["samples"][1]["button"] = "House"
    if fault == "offer":
        r["evidence"]["offer_matches"] = False
    if fault == "url":
        r["retained"] = TASTER
    if fault == "timeout":
        r["failure"] = "timeout"
    if fault == "missing":
        r["samples"] = []
    result = landing.analyse(run)
    assert result["decision"] == "inconclusive"
    assert result["totals"]["fresh"]["variant"] == {"correct": 1, "unknown": 1, "assigned": 2}
    assert result["rows"][3]["issue"] == "First visit unresolved"


@pytest.mark.parametrize(
    "fault", ["omit", "duplicate", "time", "protocol", "url", "unsafe", "stop", "extra"]
)
def test_invalid_design(fault):
    run = trace()
    rows = run["rows"]
    if fault == "omit":
        rows.pop()
    if fault == "duplicate":
        rows[3] = rows[1]
    if fault == "time":
        rows[2]["started"] = rows[1]["started"]
    if fault == "protocol":
        run["protocol"] = "wrong"
    if fault == "url":
        rows[2]["url"] = TASTER
    if fault == "unsafe":
        rows[2]["retained"] = "https://example.org"
    if fault == "stop":
        rows[0]["status"] = 429
    if fault == "extra":
        run["decision"] = "selector"
    with pytest.raises(ValueError):
        landing.analyse(run)


def test_stopped_and_archived_runs():
    run = trace()
    for i, r in enumerate(run["rows"]):
        r.update(
            status=None if i else 429,
            failure="stopped" if i else "access",
            retained=None,
            samples=[],
            evidence=None,
        )
    result = landing.analyse(run)
    assert result["decision"] == "inconclusive"
    assert sum(r["failure"] == "stopped" for r in result["rows"]) == 7
    old = study.replay()
    assert old == json.loads(study.OUTPUT.read_text())
    assert old["decision"] == "inconclusive"
    assert all(r["status"] == 429 and r["visible"] is None for r in old["rows"])
    with pytest.raises(ValueError):
        landing.analyse(json.loads(study.TRACE.read_text()))


def test_merchant_result_changes_only_the_matching_hypothesis(monkeypatch):
    state = merchant.initial()
    offer = {"sku": "PODTRIAL-D", "url": TASTER, "variant_url": HOUSE, "blend": "House decaf"}
    support = {"A": {"surface": "ChatGPT", "task": "A"}}
    monkeypatch.setattr(landing, "collect", trace)
    fresh = merchant.update(state, merchant.Action(action="landing", revision="test"))
    plan = hypotheses.landing_test(offer, support, fresh)
    assert plan["order"] == 5 and "selector 2/2" in plan["signal"]
    assert (
        "Controlled check"
        not in hypotheses.landing_test({**offer, "sku": "other"}, support, fresh)["signal"]
    )
    assert "landing_result" not in state
    monkeypatch.setattr(merchant.pages, "scan", merchant.initial)
    assert (
        merchant.update(fresh, merchant.Action(action="scan", revision="test"))["landing_result"]
        is None
    )


def test_collector_does_not_forward_secrets_or_retain_html(monkeypatch):
    import subprocess

    private = "INVALID_MARKER"
    monkeypatch.setenv("OPENAI_API_KEY", private)

    def driver(cmd, **kw):
        assert private not in repr(kw)
        assert kw["timeout"] == 210
        data = trace()
        del data["protocol"]
        for row in data["rows"]:
            row["html"] = private
            del row["evidence"]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(data))

    monkeypatch.setattr(landing.subprocess, "run", driver)
    raw = landing.collect()
    assert private not in json.dumps(raw)
    assert landing.analyse(raw)["decision"] == "inconclusive"

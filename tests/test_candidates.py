"""Independent offer, acquisition, forecast and analyst checks for the UK pilot."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from evaluations import candidate_agent, freeze_candidates
from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import candidate_coverage as coverage
from gtm_lab.plugins.ai_visibility import candidates, collection, discovery, uk_scan, validation


def test_frozen_sources_and_unchanged_control():
    wave = candidates.frozen()
    assert wave["digest"] == "2d6fdce6380e073c68408271c6c454c62b47008cfaf41fd6f70510941c7b718f"
    assert freeze_candidates.create() == {
        k: v for k, v in wave.items() if k not in ("digest", "sealed_at")
    }
    for q in validation.frozen()["questions"]:
        assert wave["orders"]["original"]["home" if q["home"] else "plain"] == q["predictions"]
    assert [q["home"] for q in wave["questions"]] == [False, True]
    first, second = wave["questions"]
    assert first["prompt"] == second["prompt"].replace(freeze_candidates.CUE + " ", "")
    assert all(
        not any(
            k in query.casefold()
            for k in ("grind", "lavazza", "chimney", "nescafé", "torrié", "l’or")
        )
        for query in candidates.QUERIES.values()
    )


def test_reviewed_product_needs_a_discovery_path():
    d = candidates.snapshot()
    base = validation.frozen()
    pool = candidates.discover(d, base)
    assert {p["id"] for p in pool["products"] if not p["hold"]} == {"lavazza", "lor", "nescafe"}
    assert len(pool["pending"]) == 12
    del d["feeds"]["MaxiCoffee"]
    assert {p["id"] for p in candidates.discover(d, base)["products"]} == {
        "lor",
        "nescafe",
        "chimney",
    }
    del d["feeds"]["Chimney Fire category"]
    assert {p["id"] for p in candidates.discover(d, base)["products"]} == {"lor", "nescafe"}
    d["feeds"] = {}
    assert candidates.discover(d, base)["products"] == []


@pytest.mark.parametrize(
    "change",
    [
        {"machine": "Vertuo"},
        {"machine": "Nespresso"},
        {"pack": 30},
        {"single": False},
        {"availability": "Conflicting"},
        {"availability": "Unavailable"},
        {"pence": 600},
        {"pence": None},
        {"currency": "EUR"},
        {"decaf": False},
    ],
)
def test_unqualified_listing_cannot_enter_ranking(change):
    d = candidates.snapshot()
    row = d["reviews"][0]
    assert candidates.decision({**row, "pence": 599}) == ""
    row.update(change)
    old = validation.frozen()
    panel = candidates.expanded(candidates.discover(d, old), old)
    assert panel["offers"]["lavazza"]["availability"] == "Pending"


def test_no_credit_for_brand_only_or_contradictions():
    wave = candidates.frozen()
    for name in [
        "Lavazza 10 x Decaf Nespresso Compatible Capsules",
        "Lavazza Decaf Vertuo Classico",
        "L’OR Espresso Decaf 50 pods",
        "Nescafé Decaf",
        "Chimney Fire Espresso",
    ]:
        assert validation.identify({"quote": name}, wave) is None


def test_shortlist_uses_channels_and_home_evidence():
    groups = coverage.pool(default_plugin().study)["groups"]
    short = coverage.shortlist(groups)
    assert len(short) == 4
    assert {(k, p["home"]) for k, group in groups.items() for p in group if p["name"] in short} == {
        ("Direct", True),
        ("Machine maker", False),
        ("Retailer", True),
        ("Retailer", False),
    }
    assert coverage.shortlist({k: list(reversed(group)) for k, group in groups.items()}) == short
    assert not coverage.shortlist(groups, 0)


def test_generic_new_links_are_leads_only_and_failures_are_atomic(monkeypatch):
    study = default_plugin().study
    stamp = study.board.stamp
    with pytest.raises(ValueError, match="scope"):
        uk_scan.fetch("https://example.org", category=True)

    def fetch(url, *, category):
        assert category and url in candidates.INDEXES.values()
        if "chimney" in url:
            raise TimeoutError
        return '<a href="/en-gb/10-nespresso-decaf-other-p-111.html">New</a>'

    monkeypatch.setattr(uk_scan, "fetch", fetch)
    with pytest.raises(ValueError, match="unavailable"):
        coverage.refresh(study.board)
    assert study.board.stamp == stamp

    def success(url, *, category):
        if "chimney" in url:
            return '<a href="/products/decaf-pods">other</a>'
        return (
            fetch(url, category=category)
            + fetch(url, category=category)
            + (
                '<a href="/en-gb/50-nespresso-decaf-bulk-p-112.html">wrong</a>'
                '<a href="https://another.test/10-nespresso-decaf-example">external</a>'
            )
        )

    monkeypatch.setattr(uk_scan, "fetch", success)
    before = coverage.pool(study)
    study.board = discovery.update(
        study.board, discovery.Action(action="categories", revision=stamp), study.data.brief
    )
    after = coverage.pool(study)
    assert before["groups"] == after["groups"]
    assert len(after["pending"]) == len(before["pending"]) + 2
    with pytest.raises(ValueError, match="No additional"):
        coverage.refresh(study.board)
    assert "other-p-111" not in json.dumps(coverage.report(study))


def test_fresh_pair_scores_differ_from_replay_and_never_leak(monkeypatch):
    study = default_plugin().study
    wave = candidates.frozen()
    sample = json.loads(
        (Path(__file__).parents[1] / "evaluations/candidate-v2-cards.json").read_text()
    )
    seal = datetime.fromisoformat(wave["sealed_at"])
    synthetic = datetime.now(UTC) - timedelta(minutes=3)
    shifted = {**wave, "sealed_at": synthetic.isoformat()}
    monkeypatch.setattr(candidates, "frozen", lambda: shifted)
    entries = []
    for i, q in enumerate(wave["questions"]):
        item = sample[q["id"]]
        assert datetime.fromisoformat(item["at"]) > seal
        lines = [
            {"role": "Recommended", "quote": x["name"], "link": x["url"], "rank": j}
            for j, x in enumerate(item["organic"], 1)
        ]
        data = collection.Submission(
            task=q["id"],
            prompt=q["prompt"],
            text="PRIVATE " + " ".join(l["quote"] for l in lines),
            lines=lines,
            sources=list({l["link"] for l in lines}),
            observed_at=synthetic + timedelta(seconds=i + 1),
            confirmed=True,
            setup="PRIVATE",
            revision=study.board.stamp,
            review={"label": "absent", "note": "Fixture"},
        )
        with pytest.raises(ValueError, match="freeze"):
            collection.record(study, data.model_copy(update={"observed_at": synthetic}))
        entries.append(collection.record(study, data))
    for rows in (
        entries[:1],
        entries + entries[:1],
        [entries[0], dict(entries[1], forecast=wave["control"])],
    ):
        assert "runs" not in coverage.overview(study, rows)["fresh"]
    report = coverage.report(study, entries)
    assert "PRIVATE" not in json.dumps(report)
    assert "runs" not in report["candidates"]["replay"]
    trial = report["candidates"]["fresh"]
    assert trial["original"] == {"recognised": 3, "eligible": 3}
    assert trial["expanded"] == {"recognised": 4, "eligible": 3}
    channel = next(r for r in trial["runs"] if r["id"] == "channel")
    assert channel["original"]["exact"] == channel["expanded"]["exact"] == 3
    assert trial["questions"][0]["observed"] == ["volluto", "arpeggio", None]
    assert trial["questions"][1]["observed"] == ["torrie", "chimney", None]


def test_offline_analyst_uses_both_tools_and_skills():
    outcomes = asyncio.run(candidate_agent.run())
    assert len(outcomes) == 3
    assert all(all(row["checks"].values()) for row in outcomes)

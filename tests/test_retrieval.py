"""Replay a synthetic reviewed pair and perturb inputs without calling a platform."""

import json
from copy import deepcopy

import pytest

from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import intent, retrieval
from gtm_lab.plugins.ai_visibility.collection import tasks
from gtm_lab.plugins.ai_visibility.query_plans import SEARCHES


@pytest.fixture
def examples():
    study = default_plugin().study
    panel = json.loads(retrieval.PANEL.read_text())
    offers = {o["id"]: o for o in panel["offers"]}
    answers = []
    for arm, keys in [
        ("original", ["volluto", "arpeggio", "vienna", "cosmai", "illy"]),
        ("composting", ["torrie", "grind", "eden"]),
    ]:
        key = next(
            k
            for k, t in tasks(study).items()
            if t["surface"] == "ChatGPT Search" and t["prompt"] == SEARCHES[arm]
        )
        lines = [
            {
                "role": "Recommended",
                "rank": i,
                "pick": i == 1,
                "quote": offers[k]["name"] + " decaf 10 pods",
                "link": offers[k]["url"] + "?utm_source=example",
                "result": {"state": "Outside catalogue"},
            }
            for i, k in enumerate(keys, 1)
        ]
        extra = {
            **lines[0],
            "role": "Mention",
            "pick": False,
            "rank": None,
            "quote": "Private note",
        }
        answers.append(
            {
                **tasks(study)[key],
                "task": key,
                "revision": study.revision,
                "origin": "exploration",
                "matches": [extra, *reversed(lines)],
                "review": {"label": "absent" if arm == "original" else "unknown"},
                "observed_at": "2026-12-16T11:00:00Z",
            }
        )
    return study, panel, answers


def test_replay_scores_and_cutoffs(examples):
    study, _, entries = examples
    unchanged = deepcopy(entries)
    data = retrieval.overview(study, entries)
    assert unchanged == entries and "Private note" not in json.dumps(data)
    assert len(data["probes"]) == 18
    scores = {r["id"]: r["score"] for r in data["runs"]}
    assert scores["channel"] == {
        "exact": 6,
        "overlap": 6,
        "all": 6,
        "total": 8,
        "picks": 2,
        "known_picks": 2,
    }
    assert scores["source"]["exact"] == 3 and scores["preference"]["overlap"] == 4
    assert data["truth"]["original"]["absent"]
    assert data["truth"]["composting"]["cards"] == ["torrie", "grind", "eden"]
    grid = {(p["key"], p["depth"]): p for p in data["probes"]}
    assert grid["full", 5]["score"]["exact"] == 4
    assert grid["full", 10]["score"]["exact"] == 6
    assert grid["category", 5]["score"]["exact"] == 6
    assert grid["category", 3]["score"]["exact"] == 4
    assert "grind" not in grid["category", 5]["orders"]["original"]


def test_no_outcome_leakage(examples):
    study, panel, entries = examples
    ref = retrieval.overview(study, entries)
    a, b = entries[1]["matches"][1:3]
    a["rank"], b["rank"] = b["rank"], a["rank"]
    changed = retrieval.overview(study, entries)
    assert {r["id"]: r["orders"] for r in ref["runs"]} == {
        r["id"]: r["orders"] for r in changed["runs"]
    }
    assert [p["orders"] for p in ref["probes"]] == [p["orders"] for p in changed["probes"]]
    score = next(r["score"] for r in changed["runs"] if r["id"] == "channel")
    assert score["exact"] == 4 and score["overlap"] == 6 and score["picks"] == 2
    # The rule responds to new offers. It does not hard-code a product order.
    panel["offers"].append(
        {**panel["offers"][0], "id": "other", "channel": "Direct", "pence": 320, "home": True}
    )
    runs, _ = retrieval.predict(panel, intent.overview(study))
    rule = next(r for r in runs if r["id"] == "channel")
    assert rule["orders"]["composting"][0] == "other"
    assert rule["orders"]["original"][0] == "volluto"


@pytest.mark.parametrize(
    "change",
    [
        "surface",
        "revision",
        "prompt",
        "origin",
        "missing",
        "duplicate",
        "sponsored",
        "gap",
        "unranked",
    ],
)
def test_ineligible_capture_withholds_result(examples, change):
    study, _, entries = examples
    if change == "missing":
        entries.pop()
    elif change == "duplicate":
        entries.append(entries[1])
    elif change == "sponsored":
        entries[1]["matches"][1].update(role="Sponsored", rank=None)
    elif change in ("gap", "unranked"):
        entries[1]["matches"][1]["rank"] = 5 if change == "gap" else None
    else:
        entries[1][change] = "other"
    data = retrieval.overview(study, entries)
    assert not data["leaders"] and set(data["truth"]) == {"original"}
    assert all(r["score"] is None for r in data["runs"] + data["probes"])


def test_uncertain_identity_cannot_earn_credit(examples):
    study, _, entries = examples
    entries[0]["matches"][-1]["quote"] = "Decaf 10 pods"
    entries[0]["matches"][-2]["quote"] = "Arpeggio decaf 30 pods"
    entries[1]["matches"][2]["result"] = {"state": "Conflict"}
    data = retrieval.overview(study, entries)
    assert data["truth"]["original"]["cards"][:3] == [None, None, "vienna"]
    assert data["truth"]["composting"]["cards"] == ["torrie", None, "eden"]
    assert data["runs"][0]["score"]["exact"] == 3
    assert data["runs"][0]["score"]["known_picks"] == 1


def test_gate_and_screening(examples):
    study, panel, _ = examples
    row = intent.overview(study)["pairs"][1]["composting"]
    for change in (
        {"sku": None},
        {"position": None},
        {"price": "6.00"},
        {"stock": "unknown"},
        {"plan": "Required"},
    ):
        assert retrieval.gate({**row, **change}, 5) != "Included"
    offers = panel["offers"]
    order = retrieval.rank(offers, (), False)
    assert order == retrieval.rank(list(reversed(offers)), (), False)
    assert not {"cosmai", "illy", "letterbox"} & set(order)
    assert retrieval.blocked({**offers[0], "price": 0, "pence": 600})

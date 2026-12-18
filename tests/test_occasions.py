"""Independent paired oracles, reversal, evidence attribution and hold conditions."""

import json
from copy import deepcopy

import pytest
from paired_fixtures import child
from paired_fixtures import content_sample as sample

from gtm_lab.plugins.ai_visibility.evaluators.answers import assess_output
from gtm_lab.plugins.ai_visibility.experiments import occasions as o


def test_replay_is_minimal_and_keeps_counterexamples_and_controls_separate():
    data = json.loads(o.REPLAY.read_text())
    assert data["total"] == 48
    seen = set()
    for pairs in data["platforms"].values():
        for p in pairs:
            for key in ("neutral", "dinner"):
                item = p[key]
                assert item.keys() == {"slot", "pick", "rank", "blend", "cues", "flagged"}
                assert item["slot"] not in seen
                seen.add(item["slot"])
    assert len(seen) == 24
    chat, muse, google = [o.describe(k, v) for k, v in data["platforms"].items()]
    assert [x["shortlist"] for x in chat["counts"]] == [0, 3]
    assert [x["picks"] for x in chat["counts"]] == [{"Torrié": 4}] * 2
    assert "Torrié won all 8 choices" in chat["signal"]
    assert "1/4 neutral and 3/4 after-dinner" in muse["signal"]
    assert [x["wins"] for x in google["counts"]] == [4, 4]
    assert [x["wins"] for x in muse["counts"]] == [1, 3]
    assert [x["blends"] for x in muse["counts"]] == [{"Grind House": 4}, {"Grind Dark": 4}]
    assert muse["pairs"][-1]["dinner"]["pick"] == "Torrié"
    assert muse["pairs"][1]["dinner"]["flagged"]
    assert "Flavour" in google["pairs"][1]["dinner"]["cues"]


def test_scores_follow_new_reviews_exclude_unranked_and_do_not_fill_from_replay():
    s, rows = child()
    prior = deepcopy(rows)
    a = o.report(s, rows)
    assert "Synthetic" in a["answer"]
    assert a == o.report(s, rows[::-1]) and rows == prior
    plan = a["occasions"]
    assert len({tuple(order) for order in plan["orders"]}) == 6
    assert plan["prompts"]["Morning"].replace(" for the morning", "") == plan["prompts"]["Neutral"]
    assert "occasions" not in o.report(*sample())
    assert "occasions" not in o.report(s, rows[:-1])
    first = next(r for r in rows if r["matches"])
    m = first["matches"][0]
    m["pick"] = False
    m["quote"] = "Grind Dark Decaf 10 pods"
    before = o.report(s, rows)["occasions"]["platforms"][0]["pairs"][0]["neutral"]
    assert before["pick"] == "No pick" and before["blend"] == "Grind Dark"
    m["quote"] = "Grind House Decaf or Dark Decaf"
    assert (
        o.extract(s, rows)["platforms"][first["surface"]][0]["neutral"]["blend"]
        == "Grind unresolved"
    )
    m["rank"] = None
    assert "occasions" not in o.report(s, rows)
    rows[-1]["review"]["label"] = "incompatible"
    assert "occasions" not in o.report(s, rows)
    assert (
        assess_output(
            [{"tool": "analyse_shopper_occasions", "result": a}],
            "Morning won and proves the cause.",
        )["state"]
        == "review"
    )


@pytest.mark.parametrize(
    "text,want",
    [
        ("I would pick Grind House Decaf for caramel.\n\nRave is certified.", ["Flavour"]),
        ("I'd pick Rave for its intensity. Grind is another option.", []),
        ("I would pick Grind House Decaf, but Rave is certified.", []),
        ("I'd pick Grind House Decaf. Not certified.", []),
        (
            "My pick is Grind House Decaf made with Swiss Water, intensity 8.",
            ["Intensity", "Decaf method"],
        ),
    ],
)
def test_qualify_choice_language(text, want):
    assert o.cues(text, "Grind House", {"quote": "Grind House Decaf"}) == want


@pytest.mark.parametrize(
    ("title", "selector", "expected"),
    [
        ("Grind | Coffee Pods | House Decaf | Taster Pack 10 Pods | Co…", "", True),
        ("Grind | Coffee Pods | House Decaf | not recommended", "", False),
        ("10 Pod Box (House Decaf)\ngrind.co.uk · grind.co.uk", "40922412449849", True),
        ("10 Pod Box (Dark Decaf) at £4.75 for 10 direct from Grind", "41179960999993", True),
        ("10 Pod Box (Dark Decaf) at £4.75 for 10 direct from Grind", "40922412449849", False),
        ("10 Pod Box (Dark Decaf) at £4.75 for 10 direct from Grind", "", False),
        ("10 Pod Box (Dark Decaf). I would avoid this.", "41179960999993", False),
        ("10 Pod Box (Dark Decaf). Should be avoided.", "41179960999993", False),
        ("10 Pod Box (Dark Decaf). This is unsuitable.", "41179960999993", False),
        ("Other brand pods sold by Grind", "40922412449849", False),
    ],
)
def test_box_attribution_requires_product_evidence(title, selector, expected):
    study, rows = child()
    row = next(r for r in rows if r["matches"])
    url = "https://grind.co.uk/products/taster-pack-pods"
    row["matches"][0].update(quote=title, link=url + ("?variant=" + selector if selector else ""))
    row["text"] = title
    observed = o.extract(study, rows)["platforms"][row["surface"]][0]["neutral"]
    assert (observed["rank"] == 1) is expected
    assert observed["pick"].startswith("Grind ") is expected


def test_recorded_occasion_replay_rejects_modified_or_missing_evidence(tmp_path, monkeypatch):
    from gtm_lab.bootstrap import default_plugin
    from gtm_lab.workspace.settings import SEED

    study = default_plugin().study
    study.project = SEED.id
    assert "occasions" in o.report(study, [])
    changed = json.loads(o.REPLAY.read_text())
    changed["platforms"]["ChatGPT Search"][0]["neutral"]["pick"] = "Grind House"
    path = tmp_path / "grind-occasions.json"
    path.write_text(json.dumps(changed))
    monkeypatch.setattr(o, "REPLAY", path)
    result = o.report(study, [])
    assert "occasions" not in result
    assert "unavailable" in result["answer"].lower()
    path.unlink()
    result = o.report(study, [])
    assert "occasions" not in result
    assert "unavailable" in result["answer"].lower()

"""The sealed predictions and the later observations must stay independent."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from evaluations.freeze_retrieval import create
from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import collection, holdout, validation


def test_wave_reproduces_precollection_rules_and_new_prompts():
    wave = validation.frozen()
    assert wave["digest"] == "b301ac984d53fb12c1b1f78ac354cbcfeda4851194980d002d72165da236e08d"
    generated = create()
    source_hashes = generated.pop("files")
    assert source_hashes.keys() == wave["files"].keys()
    assert source_hashes["validation.py"] == wave["files"]["validation.py"]
    # The rebased ranker must reproduce the forecast values. Source hashes in the
    # original seal are historical provenance and are verified with the artifact.
    assert generated == {k: v for k, v in wave.items() if k not in {"digest", "sealed_at", "files"}}
    tasks = collection.tasks(default_plugin().study)
    other = {q["prompt"] for q in tasks.values() if q["track"] != "Validation"}
    prompts = [q["prompt"] for q in wave["questions"]]
    assert len(set(prompts)) == 4 and not other.intersection(prompts)
    assert [q["home"] for q in wave["questions"]] == [False, True, True, False]
    assert all(len(q["predictions"]) == 6 for q in wave["questions"])


def test_original_frozen_wave_bytes():
    assert sha256(validation.LOCK.read_bytes()).hexdigest() == (
        "b29b5ceb969849e7b8f365dd57b3ffe7bd0426b92ee218f82691a84e5f3e740a"
    )


def test_seal_rejects_tampering(tmp_path, monkeypatch):
    wave = validation.frozen()
    wave["questions"][0]["predictions"]["channel"].reverse()
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(wave))
    monkeypatch.setattr(validation, "LOCK", path)
    with pytest.raises(ValueError, match="integrity"):
        validation.frozen()


def line(quote, rank, role="Recommended", link=""):
    return {"quote": quote, "role": role, "rank": rank, "pick": False, "link": link}


def test_organic_ranks_are_fixed_and_links_independent():
    wave = validation.frozen()
    offer = wave["offers"]["arpeggio"]["url"]
    lines = [
        line("Arpeggio Decaf", None, "Sponsored", offer),
        line("Grind House Decaf", 3),
        line("Arpeggio Decaf", 2, link="https://example.org/pods"),
        line("New decaf", 1),
        line("Volluto decaf", 4),
    ]
    actual = validation.classify(lines, wave)
    assert [c["id"] for c in actual] == [None, "arpeggio", "grind"]
    score = validation.score(["grind", "arpeggio", "volluto"], actual)
    assert score == {"exact": 1, "overlap": 2, "first": 0, "linked": 0, "grind": 1}
    lines[2]["link"] = offer
    assert (
        validation.score(["grind", "arpeggio", "volluto"], validation.classify(lines, wave))[
            "linked"
        ]
        == 1
    )
    with pytest.raises(ValueError, match="consecutive"):
        validation.cards([lines[2]])


def test_conflicts_and_duplicate_products_cannot_earn_points():
    wave = validation.frozen()
    for quote in [
        "Arpeggio",
        "Vertuo Arpeggio decaf",
        "Volluto decaf 20 pods",
        "Arpeggio or Volluto decaf",
    ]:
        assert validation.identify(line(quote, 1), wave) is None
    cards = validation.classify([line("Volluto Decaf", 1), line("Volluto decaffeinato", 2)], wave)
    assert [c["id"] for c in cards] == ["volluto", None]


def test_refuse_partial_stale_early_or_duplicate_evidence(monkeypatch):
    study = default_plugin().study
    wave = validation.frozen()
    now = datetime.now(UTC)
    wave["sealed_at"] = (now - timedelta(seconds=20)).isoformat()
    monkeypatch.setattr(validation, "frozen", lambda: wave)
    rows = []
    for q in wave["questions"]:
        data = collection.Submission(
            task=q["id"],
            prompt=q["prompt"],
            text="Private detail. Unknown decaf",
            lines=[line("Unknown decaf", 1)],
            revision=study.board.stamp,
            confirmed=True,
            observed_at=now,
            setup="private session",
            review={"label": "absent", "note": "test"},
        )
        rows.append(collection.record(study, data))
    with pytest.raises(ValueError, match="sealed"):
        collection.record(
            study,
            data.model_copy(update={"observed_at": datetime.fromisoformat(wave["sealed_at"])}),
        )
    for patch in (
        {"revision": "old"},
        {"forecast": "wrong"},
        {"origin": "exploration"},
        {"prompt": "reworded"},
        {"observed_at": wave["sealed_at"]},
        {"observed_at": (now + timedelta(days=1)).isoformat()},
    ):
        assert not holdout.overview(study, [dict(rows[0], **patch), *rows[1:]])["runs"]
    for partial in [rows[:3], rows + rows[:1]]:
        info = holdout.overview(study, partial)
        assert not info["runs"] and all("predictions" not in q for q in info["questions"])
    report = holdout.report(study, rows)
    info = report["validation"]
    assert info["slots"] == 12 and info["unmatched"] == 4 and info["missing"] == 8
    assert len(info["leaders"]) == 6 and all(r["exact"] == 0 for r in info["runs"])
    assert "private" not in json.dumps(report).casefold()
    assert "Unknown decaf" not in json.dumps(report)


def test_published_product_card_extract_reproduces_wave_one():
    wave = validation.frozen()
    path = Path(__file__).resolve().parents[1] / "evaluations/chatgpt-holdout-v1-cards.json"
    answers = json.loads(path.read_text())
    previous = datetime.fromisoformat(wave["sealed_at"])
    for q in wave["questions"]:
        answer = answers[q["id"]]
        at = datetime.fromisoformat(answer["at"])
        assert previous < at
        previous = at
        lines = [
            line(item["name"], i, link=item["url"]) for i, item in enumerate(answer["organic"], 1)
        ]
        q["actual"] = validation.classify(lines, wave)
    runs = {
        key: holdout.compare(key, rule, wave["questions"])
        for key, rule in wave["strategies"].items()
    }
    assert {k: r["exact"] for k, r in runs.items()} == {
        "channel": 4,
        "direct": 3,
        "maker": 1,
        "source": 1,
        "price": 0,
        "preference": 0,
    }
    champion = runs[wave["champion"]]
    assert (champion["first"], champion["overlap"], champion["linked"]) == (2, 4, 3)
    assert champion["presence"] == {"hit": 1, "absent": 2, "false_alarm": 1, "miss": 0}
    assert sum(bool(c["id"]) for q in wave["questions"] for c in q["actual"]) == 5

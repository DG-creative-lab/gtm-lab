"""Independent checks for the paired protocol and analyst. All answers here are synthetic."""

from copy import deepcopy
from itertools import product
from math import comb

import pytest
from paired_fixtures import exercise, freeze, source

from gtm_lab.bootstrap import default_plugin
from gtm_lab.campaigns.brief import Campaign
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import feedback, reassessment
from gtm_lab.plugins.ai_visibility.discovery import Action, Check
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.merchant_pages import TASTER, TORRIE
from gtm_lab.plugins.ai_visibility.plugin import Visibility
from gtm_lab.plugins.ai_visibility.replication import report


def test_pilot_preserved_no_inference_and_schedule_survives_serialisation():
    old = source()
    original = old.data.model_dump_json()
    assert "replication" not in old.data.model_dump()
    pilot = report(old, [])["replication"]
    assert pilot["pilot_pairs"] == 0 and "platforms" not in pilot
    frozen = freeze(old)
    assert len(frozen.plan) == 48 and old.data.model_dump_json() == original
    restored = Study(Campaign.model_validate_json(frozen.data.model_dump_json()))
    assert restored.revision == frozen.revision and restored.revision != old.revision
    rows = list(restored.plan.values())
    assert [rows[i]["surface"] for i in (0, 12, 24, 36)] == [
        "ChatGPT Search",
        "Meta Muse",
        "Google AI Mode",
        "ChatGPT Search",
    ]
    for n in range(4):
        for offset in (0, 4, 8):
            start = n * 12 + offset
            assert [r["case"] for r in rows[start : start + 4]] == (
                ["cue", "base"] if n % 2 else ["base", "cue"]
            ) + ["unspecified", "other"]
    assert {r["prompt"] for r in rows} == {r["prompt"] for r in old.plan.values()}


def test_frozen_paired_rates_gains_and_order_are_not_pooled():
    s, rows = exercise()
    plugin = Visibility(s)
    q = Question(text="How repeatable were the recommendations across platforms?")
    assert plugin.route(q, []) == "assess_replication"
    tool = next(t for t in plugin.tools(q, rows) if t.name == "assess_replication")
    result = tool.call()
    assert "Synthetic" in result["answer"]
    d = result["replication"]
    assert "schedule" not in d and d["common"] == [1, 2, 3, 4] and d["next"] is None
    assert d == report(s, list(reversed(rows)) + [rows[0]], compact=True)["replication"]
    chat, muse, google = [p["metrics"][0] for p in d["platforms"]]
    assert chat["baseline"] == {"n": 4, "hits": 2, "agreement": 33.3, "interval": [15.0, 85.0]}
    assert chat["variant"] == {"n": 4, "hits": 3, "agreement": 50.0, "interval": [30.1, 95.4]}
    assert [chat[k] for k in ("gains", "losses", "ties", "delta", "by_order")] == [
        2,
        1,
        1,
        25,
        [0, 1],
    ]
    assert muse["baseline"] == {"n": 4, "hits": 0, "agreement": 100, "interval": [0, 49]}
    assert google["delta"] == 100 and google["variant"]["interval"] == [51, 100]
    # Four gains imply lower bound 2*(.05/4)**.25 - 1 before outward rounding.
    assert google["change_interval"] == [-33.2, 100]
    assert all(m["delta"] == 0 for p in d["platforms"] for m in p["metrics"][1:])


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "stale",
        "provider",
        "order",
        "session",
        "settings",
        "unknown",
        "control",
        "case",
        "repeat",
        "surface",
        "prefreeze",
    ],
)
def test_invalid_round_only_removes_its_own_pair(change):
    s, rows = exercise()
    a, b = rows[:2]
    if change == "missing":
        rows.pop(0)
    elif change == "control":
        rows.pop(2)
    elif change == "order":
        b["observed_at"] = a["observed_at"]
    elif change == "session":
        a["conditions"]["session"] = "signed out"
    elif change == "settings":
        b["conditions"]["settings"] = "changed"
    elif change == "unknown":
        a.pop("conditions")
    elif change == "prefreeze":
        a["observed_at"] = "2019-12-31T00:00:00Z"
    else:
        a.update(
            {
                "stale": {"revision": "old"},
                "provider": {"origin": "serpapi"},
                "case": {"case": "other"},
                "repeat": {"repeat": 2},
                "surface": {"surface": "Meta Muse"},
            }[change]
        )
    data = report(s, rows)["replication"]
    assert data["common"] == [2, 3, 4]
    assert [p["pairs"] for p in data["platforms"]] == [3, 4, 4]
    assert len(data["issues"]) == 1
    assert all(
        m["variant"]["interval"] is None and m["change_interval"] is None
        for m in data["platforms"][0]["metrics"]
    )


def test_unranked_position_does_not_destroy_reviewed_choice_or_mask_harm():
    s, rows = exercise()
    rows[1]["matches"][0].update(rank=None, pick=True)
    rows[3]["review"]["label"] = "incompatible"
    d = report(s, rows[:-1])["replication"]
    assert d["harms"] == ["R01-004"] and "Pause" in d["advice"]
    assert d["platforms"][0]["controls"]["incompatible"] == 1
    rank, pick, verified = d["platforms"][0]["metrics"]
    assert rank["rounds"] == [2, 3, 4] and rank["change_interval"] is None
    assert pick["delta"] == 25 and verified["delta"] == 0 and pick["rounds"] == [1, 2, 3, 4]


def test_all_four_pair_outcome_sequences_and_mirrored_change():
    from gtm_lab.plugins.ai_visibility.replication import _metric

    for seq in product(product([False, True], repeat=2), repeat=4):
        pairs = [(i, {"picked": a}, {"picked": b}) for i, (a, b) in enumerate(seq, 1)]
        m = _metric(pairs, "picked", 4)
        mirror = _metric([(i, b, a) for i, a, b in pairs], "picked", 4)
        assert m["delta"] == 25 * sum(b - a for a, b in seq)
        assert m["gains"] + m["losses"] + m["ties"] == 4
        assert m["change_interval"] == [-x for x in reversed(mirror["change_interval"])]
        assert m["change_interval"][0] <= m["delta"] <= m["change_interval"][1]
        for j, side in enumerate(("baseline", "variant")):
            agreements = sum(seq[i][j] == seq[k][j] for i in range(4) for k in range(i))
            assert m[side]["agreement"] == round(100 * agreements / comb(4, 2), 1)


def test_unsupported_scope_and_nonmatching_wording():
    study = source()
    study.plan["x0-1"]["prompt"] = "Different question"
    with pytest.raises(ValueError, match="Align"):
        freeze(study)
    assert "replication" not in report(study, [])
    other = source()
    del other.plan["x0-1"]
    with pytest.raises(ValueError, match="same shoppers"):
        freeze(other)


def test_order_reversal_warning_and_assessment():
    s, rows = exercise()
    for row in rows:
        if row["surface"] == "ChatGPT Search" and row["case"] in ("base", "cue"):
            hit = (row["case"] == "base") == bool(row["repeat"] % 2)
            row["matches"][0]["quote"] = "Grind decaf" if hit else "Other"
            row["review"]["label"] = "unknown" if hit else "absent"
    result = report(s, rows)
    assert "direction changes" in result["answer"]
    notes = Visibility(s).assess_output(
        [{"tool": "assess_replication", "result": result}],
        "This proves that results are statistically significant.",
    )["notes"]
    assert any("causality" in n for n in notes)


def test_bundled_legacy_revisions_remain_readable():
    study = default_plugin().study
    assert "replication" not in study.data.model_dump()
    assert report(study, [])["replication"]["planned"] == 24


def test_protocol_failure_remains_visible_and_no_selective_replacement():
    s, rows = exercise()
    rows[5]["conditions"]["settings"] = "changed"
    result = report(s, rows)
    assert result["replication"]["common"] == [2, 3, 4]
    assert "separate study" in result["answer"]
    notes = Visibility(s).assess_output(
        [{"tool": "assess_replication", "result": result}],
        "Replace the compromised Meta pair under the same protocol.",
    )["notes"]
    assert any("Preserve excluded" in n for n in notes)
    del s.plan["R01-002"]
    assert "replication" not in report(s, rows[0:1] + rows[2:])


def test_paired_interval_coverage_for_balanced_and_skewed_probabilities():
    from gtm_lab.plugins.ai_visibility.replication import _change_interval

    # Enumerate the multinomial sampling distribution for a small study.
    for n in (2, 4, 8, 12):
        bounds = {(w, l): _change_interval(w, l, n) for w in range(n + 1) for l in range(n - w + 1)}
        for gain in range(11):
            for loss in range(11 - gain):
                delta = 10 * (gain - loss)
                coverage = sum(
                    comb(n, w)
                    * comb(n - w, l)
                    * (gain / 10) ** w
                    * (loss / 10) ** l
                    * ((10 - gain - loss) / 10) ** (n - w - l)
                    for (w, l), (lo, hi) in bounds.items()
                    if lo <= delta <= hi
                )
                assert coverage >= 0.95


def merchant_replay(monkeypatch):
    study, rows = exercise()
    offers = [
        {
            "blend": blend,
            "sku": sku,
            "selector": selector,
            "pack": 10,
            "price": "£4.75",
            "availability": "In stock",
        }
        for blend, sku, selector in [("House decaf", "one", "123"), ("Dark decaf", "two", "456")]
    ]
    check = Check(
        at="2026-01-01T00:00:00+00:00",
        status="Signals found",
        digest="a" * 64,
        offers=offers,
        signals=["10 pods in heading", "House decaf", "Dark decaf", "Order control wording"],
    )
    calls = []

    def inspect(url):
        calls.append(url)
        return check, {}

    monkeypatch.setattr(feedback.uk_scan, "inspect", inspect)
    for row in rows:
        if row["case"] != "cue":
            continue
        m = row["matches"][0]
        if row["surface"] == "Google AI Mode":
            m.update(
                quote="Grind Dark Decaf 10 pods", link=TASTER + "?variant=456", rank=1, pick=True
            )
            row["matches"].append(
                {
                    **m,
                    "quote": "10 Pod Box (House Decaf)",
                    "link": TASTER + "?variant=123",
                    "rank": 2,
                    "pick": False,
                }
            )
            row["text"] = m["quote"] + "\n10 Pod Box (House Decaf)\ngrind.co.uk · grind.co.uk"
        if row["surface"] == "ChatGPT Search":
            m.update(quote="Torrié Home Compostable Decaf 10 pods", link=TORRIE, rank=1, pick=True)
            row["matches"].append(
                {
                    **m,
                    "quote": "Grind House Decaf 10 pods",
                    "link": TASTER,
                    "rank": 2,
                    "pick": False,
                }
            )
            row["text"] = m["quote"] + "\nGrind House Decaf 10 pods\n£64.20\nOther seller\n"

    def apply(action):
        links = feedback.reconcile(study, rows, study.board)["links"]
        targets = sorted(item["url"] for item in links if item["page_url"] == TASTER)
        cmd = Action(action=action, urls=targets[:1], revision=study.board.stamp)
        study.board = feedback.from_response(study, rows, cmd)

    return study, rows, apply, calls


def test_reassessment_trace_distinguishes_selector_listing_and_choice(monkeypatch):
    s, rows, apply, calls = merchant_replay(monkeypatch)
    frozen = deepcopy(rows)
    baseline = report(s, rows)

    def run():
        return reassessment.report(s, rows)["reassessment"]

    assert run()["sources"][0]["stage"] == "New destination" and calls == []
    apply("check_response")
    draft = run()
    assert draft["sources"][0]["stage"] == "Ready for review"
    assert not any(x["now"] for x in draft["summary"])
    apply("confirm_offer")
    new = run()
    assert calls == [TASTER] and new["revision"] != draft["revision"]
    assert rows == frozen and report(s, rows) == baseline
    assert new == reassessment.report(s, list(reversed(rows)) + rows[:1])["reassessment"]
    assert new["sources"][0]["stage"] == "Reviewed"
    assert len(new["sources"][0]["slots"]) == 8
    chat, muse, google = [x for x in new["summary"] if x["arm"] == "variant"]
    assert (google["now"], google["direct"], google["picks"], google["verified"]) == (4, 4, 4, 0)
    assert chat["now"] == chat["shared"] == 4 and chat["direct"] == muse["now"] == 0
    assert len([x for x in new["lines"] if x["route"] == "Variant link"]) == 8
    assert [i["kind"] for i in new["ideas"]] == ["integrity", "certification"]
    assert all(i["slots"] and i["rival"] and i["stop"] for i in new["ideas"])
    for r in rows:
        r["text"] = r["text"].replace("£64.20", "£4.75")
    assert [i["kind"] for i in run()["ideas"]] == ["landing", "certification"]
    assert "reassessment" not in reassessment.report(source(), rows)


@pytest.mark.parametrize(
    "quote,selector,expected",
    [
        ("Grind House decaf 10 pods", "456", "Conflict"),
        ("Grind Dark decaf 60 pods", "456", "Conflict"),
        ("Grind Dark decaf 10 pods", "999", "Unresolved"),
        ("Grind Dark decaf 10 pods", "456", "Variant link"),
    ],
)
def test_selector_is_a_lead_until_checked(monkeypatch, quote, selector, expected):
    s, rows, apply, calls = merchant_replay(monkeypatch)
    row = next(x for x in rows if x["case"] == "cue" and x["surface"] == "Google AI Mode")
    rows[:] = [x for x in rows if x["surface"] == "Google AI Mode" and x["repeat"] == row["repeat"]]
    row["matches"] = row["matches"][:1]
    row["matches"][0].update(quote=quote, link=TASTER + "?variant=" + selector)
    apply("check_response")
    if selector == "999":
        with pytest.raises(ValueError, match="review the actual variant"):
            apply("confirm_offer")
    else:
        apply("confirm_offer")
    data = reassessment.report(s, rows)["reassessment"]
    assert calls == [TASTER] and data["lines"][0]["route"] == expected
    assert data["excluded"] == 11 and not data["ideas"]
    row["conditions"]["settings"] = "changed"
    blocked = reassessment.report(s, rows)["reassessment"]
    assert not blocked["lines"] and not blocked["sources"] and blocked["excluded"] == 12


def test_replay_harm_pauses_tests_and_control_cannot_supply_evidence(monkeypatch):
    s, rows, apply, _ = merchant_replay(monkeypatch)
    apply("check_response")
    apply("confirm_offer")
    control = next(x for x in rows if x["case"] == "other")
    control["review"]["label"] = "incompatible"
    control["matches"][0].update(quote="Grind Dark Decaf 10 pods", link=TASTER + "?variant=456")
    result = reassessment.report(s, rows)["reassessment"]
    assert not result["ideas"] and result["harms"] == [control["slot"]]
    assert control["slot"] not in {x["slot"] for x in result["lines"]}


def test_occasion_needs_repeated_actual_picks_and_matching_context(monkeypatch):
    s, rows, apply, _ = merchant_replay(monkeypatch)
    apply("check_response")
    apply("confirm_offer")
    assert not any(
        t["kind"] == "occasion" for t in reassessment.report(s, rows)["reassessment"]["ideas"]
    )
    for key, task in s.plan.items():
        task["prompt"] = "After dinner. " + task["prompt"]
        next(r for r in rows if r["slot"] == key)["prompt"] = task["prompt"]

    def occasion():
        return [
            t
            for t in reassessment.report(s, rows)["reassessment"]["ideas"]
            if t["kind"] == "occasion"
        ]

    (idea,) = occasion()
    assert len(idea["slots"]) == 4 and "Dark decaf" in idea["hypothesis"]
    for r in rows:
        if r["surface"] == "Google AI Mode" and r["repeat"] > 1:
            r["matches"][0]["pick"] = False
    assert occasion() == []

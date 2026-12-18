"""Local storefront diagnosis, provenance, fault injection and falsification checks."""

from hashlib import sha256

import pytest
from paired_fixtures import product_html

from evaluations import diagnosis as replay
from evaluations import storefront_archive
from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility.evaluators.answers import assess_output
from gtm_lab.plugins.ai_visibility.experiments import diagnosis as lab


def test_capture_hash_and_controls():
    raw = (
        product_html()
        + """
    <link rel="buy" href="/buy/40922412449849:1">
    <main><button class="is-selected" data-blend="House" blend-dot></button>
    <strong blend-step-note-name>House</strong>
    <input product-variant-input name="variant_id" value="40922412351545">
    <script>window.theme.currentVariant = {"id":40922412351545,"sku":"PODTRIAL-H","title":"House"};</script>
    </main>"""
    ).encode()
    ref = {"digest": sha256(raw).hexdigest(), "buy": "House Decaf · PODTRIAL-D"}
    item = storefront_archive.extract(raw, ref)
    assert item["input"] == item["theme"] == "40922412351545"
    assert item["button"] == item["label"] == "House" and item["buy"] == "House Decaf"
    with pytest.raises(ValueError):
        storefront_archive.extract(raw + b" ", ref)
    duplicate = raw.replace(b"</main>", b"<strong blend-step-note-name>Dark</strong></main>")
    with pytest.raises(ValueError):
        storefront_archive.extract(duplicate, {**ref, "digest": sha256(duplicate).hexdigest()})


def test_established_split_and_no_dark_archive():
    archive, data = lab.verified()
    assert set(archive["pages"]) == {"shared", "house"}
    shared = archive["pages"]["shared"]
    decaf = archive["pages"]["house"]
    assert shared["buy"] == "House" and decaf["buy"] == "House Decaf"
    assert shared["input"] == decaf["theme"] == decaf["input"]
    assert len(data["traces"]) == 6
    for injected, rows in data["traces"].items():
        assert len(rows) == 9 and all(set(row) == {"arm", "saved", "states"} for row in rows)
        assert lab.identify(rows[::-1]) == injected
        assert lab.identify(rows[:-1]) is None
        assert lab.identify(rows + [rows[0]]) is None
        altered = [{**rows[0], "states": ["Light"] * 3}, *rows[1:]]
        assert lab.identify(altered) is None


def test_same_output_does_not_identify_a_mechanism():
    traces = lab.verified()[1]["traces"]
    profile = {arm: "House" for arm in lab.ARMS}
    matches = {k: lab.compatible(rows, profile, {}) for k, rows in traces.items()}
    assert {k for k, v in matches.items() if v} == {"initial", "reset", "preference"}
    assert matches["preference"] == ["House"]
    assert not lab.compatible(traces["preference"], {}, {})
    assert not lab.compatible(traces["preference"], profile, {"dark": "House"})
    # Individually possible saved values are incompatible in one unchanged profile.
    assert not lab.compatible(traces["preference"], {"house": "House", "dark": "House Decaf"}, {})
    check = lab.next_check(traces)
    assert (check["arm"], check["saved"]) == ("dark", "House Decaf")
    assert len(check["outcomes"]) == 5 and all(len(o["rules"]) == 1 for o in check["outcomes"])
    assert all(
        row["states"] == [lab.NAMES[row["arm"]]] * 3
        for row in traces["aligned"]
        if row["arm"] != "shared"
    )


def test_exclude_stale_unknown_and_unattempted_evidence():
    row = {"arm": "dark", "visible": "House", "verdict": "mismatch"}
    profile = {"basis": "this", "rows": [row]}
    attempted = {"basis": "this", "rows": [{**row, "visible": None, "verdict": "unknown"}]}
    plan = {"basis": "this", "state": "restricted", "result": attempted, "observation": profile}
    assert lab.observations(plan) == ({"dark": "House"}, {})
    for override in (
        {"basis": "other"},
        {"state": "hold"},
        {"state": "running"},
        {"state": "ready"},
    ):
        assert lab.observations({**plan, **override}) == ({}, {})


@pytest.mark.parametrize("source", ["ARCHIVE", "ARTIFACT", "DRIVER"])
def test_stale_or_missing_data_abstains(tmp_path, monkeypatch, source):
    path = tmp_path / "changed"
    data = getattr(lab, source).read_text().replace('"House"', '"Light"', 1)
    path.write_text(data + " ")
    monkeypatch.setattr(lab, source, path)
    assert "diagnosis" not in lab.report(default_plugin().study, [])


def simulated_output():
    archive, config = lab.setup()
    traces = lab.verified()[1]["traces"]
    rows = []
    ids = config["ids"]
    for index, c in enumerate(config["cases"]):
        states = next(
            r["states"]
            for r in traces[c["rule"]]
            if r["arm"] == c["arm"] and r["saved"] == c["saved"]
        )
        buy = ids[lab.NAMES[c["arm"]]]
        rows.append(
            {
                "index": index,
                "saved": c["saved"],
                "selector": None if c["arm"] == "shared" else buy,
                "buy": f"/buy/{buy}:1",
                "theme": ids[states[0]],
                "readings": [
                    {"button": name, "field": ids[name], "label": name} for name in states
                ],
            }
        )
    return archive, config, {"browser": "145.0", "rows": rows}


@pytest.mark.parametrize(
    "fault",
    ["order", "selector", "buy", "saved", "theme", "button", "field", "missing", "wrong_rule"],
)
def test_browser_result_rejected_on_drift(fault):
    archive, config, raw = simulated_output()
    replay.validate(archive, config, raw)
    rows = raw["rows"]
    if fault == "order":
        rows.reverse()
    elif fault in ("selector", "buy", "theme", "saved"):
        rows[0][fault] = "Other"
    elif fault in ("button", "field"):
        rows[0]["readings"][1][fault] = "Other"
    elif fault == "missing":
        rows.pop()
    elif fault == "wrong_rule":
        rows[0]["readings"][1] = rows[9]["readings"][1]
    with pytest.raises(ValueError):
        replay.validate(archive, config, raw)


def test_reviewer_flags_overclaim():
    report = lab.report(default_plugin().study, [])
    event = {"tool": "diagnose_storefront", "result": report}
    bad = "The simulation proves the live cause."
    assert assess_output([event], bad)["state"] == "review"
    assert assess_output([event], report["answer"])["state"] == "unscored"

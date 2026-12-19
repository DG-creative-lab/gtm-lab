"""Local checks for selection, isolated sessions, stop sequences and observation scoring."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from paired_fixtures import example, product_html

from gtm_lab.plugins.ai_visibility.experiments import variant_probe as probe


def test_selection_is_scoped_and_changes_with_evidence():
    s, r = example()
    original = probe.select(s, r)
    assert original["arms"] == ["dark", "house", "shared"] and len(original["deferred"]) == 1
    r["lines"] += [r["lines"][0].copy(), {**r["lines"][0], "slot": "another"}]
    d = probe.select(s, r)
    assert d["arms"] == ["house", "dark", "shared"] and len(d["targets"][0]["slots"]) == 2
    assert original["basis"] != d["basis"]
    r["lines"][1]["flags"] = ["Seller disagreement"]
    assert probe.select(s, r)["arms"] == ["house", "shared"]
    for row in r["lines"]:
        row["url"] = "https://example.com"
    assert probe.select(s, r)["state"] == "hold"
    r["lines"][0]["url"] = probe.URLS["house"]
    r["harms"] = ["control"]
    assert probe.select(s, r)["state"] == "hold"
    r.update(harms=[], excluded=1)
    assert probe.select(s, r)["state"] == "hold"


def fixture():
    s, r = example()
    plan = probe.select(s, r)
    rows = []
    for i, arm in enumerate(plan["arms"]):
        visible = probe.TARGETS[arm][0] if arm != "shared" else "House"
        rows.append(
            {
                "arm": arm,
                "url": probe.URLS[arm],
                "started": (datetime.now(UTC) + timedelta(seconds=i * 6)).isoformat(),
                "status": 200,
                "failure": None,
                "retained": True,
                "html": product_html(),
                "samples": [
                    {"ms": t, "product": True, "button": visible, "label": visible}
                    for t in (3000, 5000)
                ],
            }
        )
    return plan, {"browser": "130.1", "rows": rows}


def test_correct_and_wrong_and_control():
    plan, raw = fixture()
    good = probe.score(plan, raw)
    assert good["state"] == "matched" and "html" not in good["rows"][0]
    assert good["rows"][-1]["verdict"] == "control"
    for v in raw["rows"][0]["samples"]:
        v.update(button="House", label="House")
    bad = probe.score(plan, raw)
    assert bad["state"] == "mismatch" and "Dark Decaf" in bad["advice"]
    assert bad["rows"][1]["verdict"] == "match"


@pytest.mark.parametrize(
    "fault",
    [
        "changed",
        "timing",
        "copy",
        "button",
        "unstable",
        "sku",
        "blend",
        "unavailable",
        "url",
        "group",
    ],
)
def test_unknown_stays_unknown(fault):
    plan, raw = fixture()
    row = raw["rows"][0]
    if fault == "changed":
        row["retained"] = False
    if fault == "timing":
        row["samples"][0]["ms"] = 1000
    if fault == "copy":
        row["samples"][0]["product"] = False
    if fault == "button":
        row["samples"][0]["button"] = None
    if fault == "unstable":
        row["samples"][0].update(label="House", button="House")
    if fault == "unavailable":
        row["status"] = 404
    if fault == "sku":
        row["html"] = row["html"].replace("PODTRIAL-E", "PODTRIAL-D")
    if fault == "blend":
        row["html"] = row["html"].replace("Dark Decaf", "Dark")
    if fault == "group":
        row["html"] = row["html"].replace("6925611401273", "123")
    if fault == "url":
        row["html"] = row["html"].replace(probe.URLS["dark"], probe.URLS["house"])
    result = probe.score(plan, raw)
    assert result["state"] == "inconclusive" and result["rows"][0]["visible"] is None


def test_stop_and_provenance():
    plan, raw = fixture()
    for kind in ("target", "order", "omit", "extra", "overlap"):
        altered = deepcopy(raw)
        rows = altered["rows"]
        if kind == "target":
            rows[0]["url"] = "https://example.org"
        if kind == "order":
            rows.reverse()
        if kind == "omit":
            rows.pop()
        if kind == "extra":
            rows[0]["verdict"] = "match"
        if kind == "overlap":
            rows[1]["started"] = rows[0]["started"]
        with pytest.raises(ValueError):
            probe.score(plan, altered)
    for i, row in enumerate(raw["rows"]):
        row.update(
            failure="stopped" if i else "access",
            status=None if i else 429,
            retained=False,
            samples=[],
            html="",
        )
    result = probe.score(plan, raw)
    assert result["state"] == "restricted" and all(v["visible"] is None for v in result["rows"])
    raw["rows"][-1]["failure"] = None
    with pytest.raises(ValueError):
        probe.score(plan, raw)


def test_profile_support_never_changes_a_controlled_verdict():
    plan, _ = fixture()
    plan.update(state="restricted", result={"state": "restricted", "rows": []})
    check = probe.ProfileCheck(
        basis=plan["basis"],
        rows=[
            {
                "url": probe.URLS[arm],
                "at": datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=i),
                "button": "House",
                "label": "House",
            }
            for i, arm in enumerate(plan["arms"])
        ],
    )
    original = deepcopy(plan)
    record = probe.record_profile(plan, check)
    assert [r["verdict"] for r in record["rows"]] == ["mismatch", "mismatch", "control"]
    assert plan == original
    for override in (
        {"observation": record},
        {"state": "ready"},
        {"state": "running"},
        {"basis": "0" * 64},
    ):
        with pytest.raises(ValueError):
            probe.record_profile({**plan, **override}, check)
    for field, value in (
        ("url", probe.URLS["shared"]),
        ("at", datetime.now(UTC) + timedelta(days=1)),
        ("at", check.rows[0].at),
    ):
        invalid = check.model_copy(deep=True)
        invalid.rows[1] = invalid.rows[1].model_copy(update={field: value})
        with pytest.raises(ValueError):
            probe.record_profile(plan, invalid)
    check.rows[0] = check.rows[0].model_copy(update={"button": "Dark Decaf"})
    assert probe.record_profile(plan, check)["rows"][0]["verdict"] == "unknown"


def test_orphaned_reservation_releases_unrelated_work_without_retry():
    study, review = example()
    plan = probe.select(study, review)
    pending = probe.reservation(plan["basis"])
    study.merchant["variant_probe"] = pending
    assert probe.select(study, review)["state"] == "running"
    pending["reserved"] = (datetime.now(UTC) - timedelta(minutes=7)).isoformat()
    assert probe.select(study, review)["state"] == "interrupted"
    assert probe.saved_result(study.merchant)["state"] == "interrupted"

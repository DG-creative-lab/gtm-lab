"""Controlled variation, integrity and failed comparisons. No live pages."""

import json
import shutil
import subprocess

import pytest
from test_merchant import group, html

from evaluations import storefront as evaluation
from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility import merchant_pages as pages
from gtm_lab.plugins.ai_visibility.experiments import storefront as lab


def test_replay_contains_every_condition_once():
    model = lab.verified()
    assert model["origin"] == "simulation"
    assert len(model["cases"]) == len({tuple(c.values()) for c in lab.assignments()}) == 72
    assert model["product"]["variants"] == {
        "House": {"id": "40922412351545", "sku": "PODTRIAL-H"},
        "House Decaf": {"id": "40922412449849", "sku": "PODTRIAL-D"},
    }
    assert all("status" not in row and "started" not in row for row in model["cases"])


@pytest.mark.parametrize(
    ("arm", "rule", "visible"),
    [
        ("grind", "default", ["House"] * 3),
        ("grind", "link", ["House", "House", "House Decaf"]),
        ("grind", "memory", ["House", "House", "House Decaf"]),
        ("variant", "default", ["House"] * 3),
        ("variant", "memory", ["House Decaf", "House", "House Decaf"]),
        ("variant", "link", ["House Decaf"] * 3),
    ],
)
def test_one_factor_at_a_time(arm, rule, visible):
    for saved, expected in zip([None, "House", "House Decaf"], visible, strict=True):
        rows = [
            c
            for c in lab.verified()["cases"]
            if (c["arm"], c["saved"], c["rule"]) == (arm, saved, rule)
        ]
        assert len(rows) == 4
        assert all(c["visible"] == expected for c in rows)
        assert all(c["verified"] == c["listed"] for c in rows)
        assert all(
            c["buy"] == ("House Decaf" if arm == "variant" and c["linked"] else "House")
            for c in rows
        )


def output():
    rows = []
    model = lab.expected()
    variants = model["product"]["variants"]
    for i, c in enumerate(model["cases"]):
        data = group()
        data["productGroupID"] = model["product"]["group"]
        data["hasVariant"][0]["url"] = pages.TASTER + "?variant=" + variants["House"]["id"]
        if not c["listed"]:
            del data["hasVariant"][1]["offers"]
        samples = [
            {"button": c["visible"], "label": c["visible"], "product": True} for _ in range(2)
        ]
        rows.append({"index": i, "samples": samples, "html": html(data, variants[c["buy"]]["id"])})
    return {"browser": "145.0", "rows": rows}


def test_synthetic_parser_and_selector_are_independent():
    rows = evaluation.validate(output())["model"]["cases"]
    assert any(r["buy"] != r["visible"] and r["verified"] for r in rows)
    assert any(r["visible"] == "House Decaf" and not r["verified"] for r in rows)


@pytest.mark.parametrize(
    "fault", ["missing", "reordered", "unstable", "button", "sku", "buy", "offer", "price"]
)
def test_reject_incomplete_or_disagreeing_browser_check(fault):
    capture = output()
    rows = capture["rows"]
    first = rows[0]
    if fault == "missing":
        rows.pop()
    elif fault == "reordered":
        rows.reverse()
    elif fault == "unstable":
        first["samples"][1]["label"] = "House Decaf"
    elif fault == "button":
        first["samples"][0]["button"] = None
    elif fault == "sku":
        first["html"] = first["html"].replace("PODTRIAL-D", "OTHER")
    elif fault == "buy":
        first["html"] = first["html"].replace("/buy/40922412351545", "/buy/40922412449849")
    elif fault == "price":
        first["html"] = first["html"].replace("4.75", "4.76")
    elif fault == "offer":
        first["html"] = rows[1]["html"]
    with pytest.raises(ValueError):
        evaluation.validate(capture)


def test_agent_abstains_on_stale_replay(tmp_path, monkeypatch):
    artifact = tmp_path / "replay.json"
    data = json.loads(lab.ARTIFACT.read_text())
    data["model"]["cases"][0]["visible"] = "House Decaf"
    artifact.write_text(json.dumps(data))
    monkeypatch.setattr(lab, "ARTIFACT", artifact)
    report = lab.report(default_plugin().study)
    assert "rules" not in report and "No result" in report["answer"]


@pytest.mark.parametrize("script", ["storefront.mjs", "landing.mjs"])
def test_changed_browser_script_invalidates_replay(tmp_path, monkeypatch, script):
    shutil.copytree(lab.ROOT / "data/examples", tmp_path / "data/examples")
    (tmp_path / "frontend").mkdir()
    for name in ("storefront.mjs", "landing.mjs"):
        shutil.copy(lab.ROOT / "frontend" / name, tmp_path / "frontend" / name)
    path = tmp_path / "frontend" / script
    path.write_text(path.read_text() + "\n// changed\n")
    monkeypatch.setattr(lab, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="stale"):
        lab.verified_replay()


@pytest.mark.parametrize(
    "path",
    ["frontend/public/storefront-study.json", "frontend/storefront.mjs", "frontend/landing.mjs"],
)
def test_replay_dependencies_select_both_ci_checks(path):
    workflow = (lab.ROOT / ".github/workflows/pr-checks.yml").read_text()
    loop = workflow.split("while IFS= read -r -d '' path; do", 1)[1].split("done <", 1)[0]
    script = (
        'backend=false; workspace=false; path="$1"\n'
        + loop
        + '\nprintf "%s %s" "$backend" "$workspace"'
    )
    result = subprocess.run(
        ["bash", "-c", script, "--", path], capture_output=True, text=True, check=True
    )
    assert result.stdout == "true true"

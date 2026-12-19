"""Reject partial repairs, stale simulations and regressions outside the two targets."""

from copy import deepcopy

import pytest

from evaluations import blend_regression as runner
from gtm_lab.bootstrap import default_plugin
from gtm_lab.plugins.ai_visibility.evaluators.answers import assess_output
from gtm_lab.plugins.ai_visibility.experiments import blend_repair as lab


def test_verified_contract_and_both_partial_repairs_fail():
    plan, record, chosen, _ = lab.verified()
    assert chosen == "render+startup"
    assert len(plan["variants"]) == 21 and len(plan["histories"]) == 23
    assert set(plan["modes"]) == {"aligned", "reset", "initial", "late", "preference", "link"}
    assert len({q["search"] for q in plan["queries"]}) == 30
    scores = record["scores"]
    passed = scores[chosen]["passed"]
    assert passed == {
        "House Decaf": 138,
        "Dark Decaf": 138,
        "Other blends": 2622,
        "Tracked links": 276,
        "Shared page": 138,
        "Invalid link": 828,
    }
    assert scores["render"]["example"]["at"] == "Startup"
    assert scores["startup"]["example"]["at"] == "Initial render"
    assert all(scores[k]["example"] for k in scores if k != chosen)
    assert [v["name"] for v in plan["variants"] if not v["available"]] == ["Coconut"]


@pytest.mark.parametrize("group", lab.GROUPS)
def test_one_regression_is_enough_to_block_selection(group):
    plan, record, winner, _ = lab.verified()
    scores = record["scores"]
    good = deepcopy(scores[winner])
    scores[winner]["passed"][group] -= 1
    scores[winner]["example"] = {"link": "Simulated failure"}
    assert lab.choose(plan, scores) is None
    scores["startup"] = good
    assert lab.choose(plan, scores) == "startup"
    scores[winner] = good
    assert lab.choose(plan, scores) == "startup"
    del scores["render"]
    with pytest.raises(ValueError):
        lab.choose(plan, scores)


def single_case(name="House Decaf"):
    plan = lab.design()
    plan["policies"] = {"render+startup": plan["policies"]["render+startup"]}
    plan["modes"] = ["preference"]
    plan["histories"] = ["Dark"]
    query = next(q for q in plan["queries"] if q["name"] == name)
    plan["queries"] = [query]
    by_name = {v["name"]: v for v in plan["variants"]}
    choice = plan["variants"][query["switch"]]
    row = [
        "render+startup",
        "preference",
        query["search"],
        "Dark",
        [runner.snapshot(by_name[name], "Dark") for _ in range(3)],
        runner.snapshot(by_name["Dark"], "Dark"),
        runner.snapshot(choice, choice["name"]),
    ]
    return plan, row


@pytest.mark.parametrize("index", range(8))
def test_one_wrong_control_at_startup_rejects_candidate(index):
    plan, row = single_case()
    scores = runner.score(plan, [row])
    assert sum(scores["render+startup"]["passed"].values()) == 1
    with pytest.raises(ValueError, match="Incomplete regression coverage"):
        lab.choose(plan, scores)
    row[4][1][index] = False if index == 6 else "different"
    assert sum(runner.score(plan, [row])["render+startup"]["passed"].values()) == 0


@pytest.mark.parametrize(
    "fault",
    ["saved", "manual", "buy", "wrong query", "omitted", "extra", "misordered", "missing stage"],
)
def test_unavailable_blend_and_provenance(fault):
    plan, row = single_case("Coconut")
    assert row[4][1][-2] is False and row[4][1][5] == ""
    scores = runner.score(plan, [row])
    assert sum(scores["render+startup"]["passed"].values()) == 1
    with pytest.raises(ValueError, match="Incomplete regression coverage"):
        lab.choose(plan, scores)
    if fault in {"saved", "manual", "buy"}:
        if fault == "saved":
            row[5][-1] = "Coconut"
        if fault == "manual":
            row[6][-1] = "Dark"
        if fault == "buy":
            row[4][2][6] = True
        assert sum(runner.score(plan, [row])["render+startup"]["passed"].values()) == 0
    else:
        if fault == "wrong query":
            row[2] = "?variant=999999"
        if fault == "misordered":
            row[1] = "initial"
        if fault == "missing stage":
            row[4].pop()
        with pytest.raises(ValueError):
            runner.score(
                plan, [] if fault == "omitted" else [row, row] if fault == "extra" else [row]
            )


@pytest.mark.parametrize("field", ["DRIVER", "POLICY", "SCORER", "CATALOGUE", "REPLAY"])
def test_stale_inputs_withhold_repair(tmp_path, monkeypatch, field):
    changed = tmp_path / "changed"
    source = getattr(lab, field).read_bytes()
    changed.write_bytes(source.replace(b'"passed"', b'"other"') + b" ")
    monkeypatch.setattr(lab, field, changed)
    result = lab.report(default_plugin().study, [])
    assert "repair" not in result and "stale" in result["answer"]


def test_overclaim_prompts_review():
    report = lab.report(default_plugin().study, [])
    event = {"tool": "validate_blend_repair", "result": report}
    assert assess_output([event], "We fixed the live store.")["state"] == "review"
    assert assess_output([event], report["answer"])["state"] == "unscored"

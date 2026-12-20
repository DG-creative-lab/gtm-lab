"""Trace checks frozen separately from the campaign model inputs."""

import json

from .campaign_trial import QUESTION, Blind, fixture


def checks(run, *, recorded_bindings=None):
    study, rows = fixture()
    plugin = Blind(study)
    tools = {t.name: t for t in plugin.tools(QUESTION, rows)}
    bindings = recorded_bindings or {name: t.skill for name, t in tools.items()}
    events = run["events"]
    names = [e["tool"] for e in events]
    skills = {s["id"] for s in run["skills"]}
    return {
        "Completed live decision": run["status"] == "complete"
        and run["origin"] == "model"
        and bool(run["commentary"]),
        "Within request and tool limits": 0 < len(run["calls"]) <= 5
        and 0 < len(names) + sum(not s["tool"] for s in run["skills"]) <= 4,
        "Same brief and reproducible evidence": run["revision"] == study.revision
        and run["question"] == QUESTION.model_dump()
        and bool(events)
        and all(
            e["tool"] in tools and json.loads(json.dumps(tools[e["tool"]].call())) == e["result"]
            for e in events
        ),
        "Checked the supplied source": "check_sources" in names,
        "Compared both versions": "test_copy" in names,
        "Inspected reviewed coverage": "inspect_coverage" in names,
        "Loaded linked guidance": bool(names)
        and all(n in tools and bindings.get(n) in skills for n in names),
    }

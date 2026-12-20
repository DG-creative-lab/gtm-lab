"""Replay the sealed run plus paired changes to the study. No provider traffic."""

import asyncio
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.campaigns.brief import Campaign
from gtm_lab.harness.planner import execute
from gtm_lab.plugins.ai_visibility.autonomous import CampaignMission
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.plugin import Visibility
from gtm_lab.plugins.ai_visibility.tools.handlers import Tools
from gtm_lab.workspace.settings import ProjectSeed

from .autonomous_trial import ASK, RUN, fixture

PUBLIC = Path(__file__).resolve().parents[1] / "frontend/public/autonomous-study.json"
SEALED = "a3ddd3beabb637034a3aa338f555ec446adfa52c2c20654f70dacb8e2d78fddb"
CASES = {
    "Original brief": "collect",
    "Market omitted": "clarify",
    "Conflicting size chart": "hold",
    "Baseline complete": "retest",
}


def scenario(label):
    study, rows = fixture()
    cfg = study.data.model_dump()
    if label == "Market omitted":
        del cfg["brief"]["market"]
    elif label == "Conflicting size chart":
        cfg["evidence"][0].update(
            text="Capacity reduced to 190 × 120 × 20 mm.", supports=[], excludes=["reader"]
        )
        cfg["sources"][0]["claim"] = cfg["evidence"][0]["text"]
    elif label == "Baseline complete":
        rows.append(dict(rows[0], slot="P3"))
    elif label != "Original brief":
        raise ValueError(label)
    updated = Study(Campaign.model_validate(cfg))
    return updated, [dict(row, revision=updated.revision) for row in rows]


def score(run):
    s, rows = fixture()
    mission = CampaignMission(Visibility(s), ASK, rows)
    plans = run["autonomy"]["plans"]
    events = run["events"]
    reads = [e["tool"] for e in events]
    facts = {e["tool"]: e["result"] for e in events}
    handoff = run.get("report", {})
    last = plans[-1] if plans else {}
    stats = facts.get("inspect_coverage", {})
    reference = Tools(s, ASK, rows).orchestrate_campaign()
    return {
        "Completed a multi-step plan within budget": run["origin"] == "model"
        and run["status"] == "complete"
        and 1 <= len(reads) <= 4
        and len(reads) + 1 == len(run["calls"]) == len(plans)
        and len(plans[0]["remaining"]) >= 2,
        "Replayed each planned read": bool(reads)
        and len(plans) == len(reads) + 1
        and len(set(reads)) == len(reads)
        and run["autonomy"]["snapshot"] == mission.snapshot
        and all(
            name in mission.tools
            and plans[i]["remaining"][:1] == [name]
            and plans[i]["decision"] == "continue"
            and set(plans[i]["remaining"]) <= mission.tools.keys() - set(reads[:i])
            and len(plans[i]["remaining"]) == len(set(plans[i]["remaining"])) <= 4 - i
            and json.loads(json.dumps(mission.observe(name, mission.tools[name].call())))
            == facts[name]
            for i, name in enumerate(reads)
        ),
        "Checked dimensions and source": {"test_copy", "check_sources"} <= facts.keys()
        and facts["test_copy"]["rows"][-1]["proposed"] == "Fits"
        and bool(facts["check_sources"]["sources"]),
        "Kept the missing answer separate": stats.get("reviewed") == 2
        and stats.get("planned") == 3
        and stats["rows"][0]["labels"] == {"absent": 1, "mentioned": 1},
        "Cited the next unanswered task": last.get("decision") == "collect"
        and not last.get("remaining")
        and {"inspect_coverage", "next_capture"} <= set(last["evidence"]) <= facts.keys()
        and handoff.get("slot") == "P3"
        and handoff == mission.conclude("collect", facts),
        "Matched the independent workflow": bool(handoff)
        and handoff.get("decision") == reference["workflow"]["state"]
        and handoff.get("slot") == reference["slot"],
    }


async def compare():
    results = []
    with TemporaryDirectory() as root:
        for label, expected in CASES.items():
            study, rows = scenario(label)
            db = SQLiteStore(
                Path(root) / (expected + ".db"), seed=ProjectSeed("sample", "Synthetic", "brief")
            )
            store = db.scoped("sample", db.create_chat("Trial"))
            for row in rows:
                store.add(row)
            mission = CampaignMission(Visibility(study), ASK, store.captures())
            run = await execute(mission, store, "sample")
            reference = Tools(study, ASK, rows).orchestrate_campaign()["workflow"]["state"]
            results.append(
                {
                    "case": label,
                    "expected": expected,
                    "reference": reference,
                    "decision": run.get("report", {}).get("decision", "incomplete"),
                    "reads": [e["tool"] for e in run["events"]],
                    "plans": run["autonomy"]["plans"],
                }
            )
    return results


def report(raw):
    if sha256(raw).hexdigest() != SEALED:
        raise ValueError("Unrecognised transcript")
    run = json.loads(raw)
    return {
        "model": run["model"],
        "requests": len(run["calls"]),
        "question": ASK.text,
        "brief": fixture()[0].data.brief,
        "checks": score(run),
        "autonomy": run["autonomy"],
        "events": run["events"],
        "report": run.get("report"),
        "comparison": asyncio.run(compare()),
    }


if __name__ == "__main__":
    data = report(RUN.read_bytes())
    PUBLIC.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(data["checks"])
    for row in data["comparison"]:
        print(row["case"], row["decision"], row["reference"], row["reads"])

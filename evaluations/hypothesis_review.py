"""Rebuild the case review without a model or any campaign data."""

import json
from hashlib import sha256

from evaluations.blind_score import ROOT, frozen
from evaluations.hypothesis_agent import CASE, SKILL, Plan

TRACE = "73dce0501f374e97b9577cae08980652675995800a6bf49bcf4d4a508e803b71"
DIGEST = "bc72d6623f82a751660fc1032a33d544c548d9d4a640d9db62bb1da3aff00b88"
DEST = ROOT / "frontend/public/hypothesis-study.json"


def audit(run):
    case = frozen(CASE, DIGEST)
    if (
        run["case"] != DIGEST
        or run["status"] != "complete"
        or run["reads"] != ["read_case"]
        or run["skill"] != sha256(SKILL.encode()).hexdigest()
        or not 2 <= len(run["calls"]) <= 3
    ):
        raise ValueError("Different case or incomplete run")
    ideas = Plan.model_validate(run["plan"]).ideas
    for idea in ideas:
        if (
            len(set(idea.evidence)) != len(idea.evidence)
            or not set(idea.evidence) <= case["facts"].keys()
        ):
            raise ValueError("Invalid evidence reference")
    return {
        **case,
        **run["plan"],
        "requests": len(run["calls"]),
        "model": run["model"],
        "landingPositions": [
            i for i, t in enumerate(ideas, 1) if {"B", "D", "E"} <= set(t.evidence)
        ],
    }


def dashboard():
    return audit(frozen(ROOT / "evaluations/hypothesis_run.json", TRACE))


if __name__ == "__main__":
    data = dashboard()
    DEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(data["landingPositions"])

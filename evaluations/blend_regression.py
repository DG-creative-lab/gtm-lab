"""Check locally rendered controls against an independent Python oracle."""

import json
import os
import subprocess

from gtm_lab.plugins.ai_visibility.experiments import blend_repair as lab


def snapshot(item, saved):
    # No implicit substitute or actionable buy target for an unknown selector.
    if item is None:
        return ["Check link", None, "", "", "", "", False, saved]
    link = "/buy/" + item["id"] + ":1" if item["available"] else ""
    return [
        item["name"],
        item["name"],
        item["id"],
        item["id"],
        item["sku"],
        link,
        item["available"],
        saved,
    ]


def score(plan, rows):
    inventory = {v["name"]: v for v in plan["variants"]}
    scores = {
        k: {
            "total": dict.fromkeys(lab.GROUPS, 0),
            "passed": dict.fromkeys(lab.GROUPS, 0),
            "example": None,
        }
        for k in plan["policies"]
    }
    known = lab.dx.verified()[1]["traces"]
    baseline = {
        (mode, lab.dx.NAMES[r["arm"]] if r["arm"] != "shared" else None, r["saved"]): r["states"]
        for mode in plan["modes"]
        for r in known[mode]
    }
    for case, actual in zip(lab.assignments(plan), rows, strict=True):
        key, mode, query, saved, group, name = case
        policy, behaviour, search, history, readings, back, changed = actual
        if (
            [policy, behaviour, search, history] != [key, mode, query["search"], saved]
            or len(readings) != 3
            or changed is None
        ):
            raise ValueError("Missing or displaced assignment")
        fallback = inventory.get(saved, inventory["House"])
        target = inventory.get(name)
        first = last = target
        if group == "Shared page":
            first = inventory["House"]
            last = fallback
        samples = [*readings, back]
        expected = [snapshot(v, saved) for v in (first, last, last, fallback)]
        manual = plan["variants"][query["switch"]]
        samples.append(changed)
        expected.append(snapshot(manual, manual["name"]))
        for item in samples:
            if not isinstance(item, list) or len(item) != 8 or type(item[6]) is not bool:
                raise ValueError("Incomplete controls")
        if (
            key == "baseline"
            and group in (*lab.TARGETS, "Shared page")
            and (mode, name, saved) in baseline
            and [x[0] for x in readings] != baseline[mode, name, saved]
        ):
            raise ValueError("Unpatched reproduction differs from prior diagnosis")
        result = scores[key]
        result["total"][group] += 1
        if expected == samples:
            result["passed"][group] += 1
        elif result["example"] is None or (
            name in lab.TARGETS
            and (
                result["example"]["link"] not in lab.TARGETS
                or (
                    result["example"]["at"] in {"Manual choice", "Return to shared page"}
                    and expected[:3] != samples[:3]
                )
            )
        ):
            stage = next(i for i, v in enumerate(expected) if v != samples[i])
            result["example"] = {
                "link": name or group,
                "saved": saved,
                "mode": mode,
                "at": (
                    "Initial render",
                    "Startup",
                    "Settled",
                    "Return to shared page",
                    "Manual choice",
                )[stage],
                "expected": expected[stage][0],
                "seen": samples[stage][0],
            }
    return scores


def run():
    plan = lab.design()
    # The driver receives inputs only. Expected blends and scoring groups stay here.
    fixture = {
        **plan,
        "queries": [{"search": q["search"], "switch": q["switch"]} for q in plan["queries"]],
    }
    output = subprocess.run(
        ["node", str(lab.DRIVER)],
        input=json.dumps(fixture),
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
        env={
            k: os.environ[k]
            for k in ("PATH", "HOME", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH")
            if k in os.environ
        },
    )
    raw = json.loads(output.stdout)
    scores = score(plan, raw["results"])
    record = {"scores": scores, "browser": raw["browser"]}
    winner = lab.choose(plan, scores)
    record["digest"] = lab.digest(plan, record)
    temp = lab.REPLAY.with_suffix(".tmp")
    temp.write_text(json.dumps(record, indent=2) + "\n")
    temp.replace(lab.REPLAY)
    print(f"Selected {winner} across {len(raw['results'])} local scenarios")
    if not winner or winner == "baseline":
        raise ValueError("No validated repair or baseline failure missing")
    for key, result in scores.items():
        print(key, result["passed"], result["example"])


if __name__ == "__main__":
    run()

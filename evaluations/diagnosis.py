"""Local Chromium evaluation. Classify without exposing the injected behaviour to the matcher."""

import json
import os
import subprocess
from collections import defaultdict

from gtm_lab.plugins.ai_visibility.experiments import diagnosis as lab


def validate(archive, config, raw):
    traces = defaultdict(list)
    ids = config["ids"]
    for index, (case, row) in enumerate(zip(config["cases"], raw["rows"], strict=True)):
        arm = case["arm"]
        selector = ids[lab.NAMES[arm]] if arm != "shared" else None
        if (
            row["index"] != index
            or row["selector"] != selector
            or row["saved"] != case["saved"]
            or row["buy"] != f"/buy/{selector or ids['House']}:1"
        ):
            raise ValueError("Assignment or buy target drift")
        states = []
        for reading in row["readings"]:
            blend = reading["label"]
            if blend not in ids or reading["button"] != blend or reading["field"] != ids[blend]:
                raise ValueError("Conflicting local controls")
            states.append(blend)
        if len(states) != 3 or row["theme"] != ids[states[0]]:
            raise ValueError("Incomplete timeline or initial state mismatch")
        traces[case["rule"]].append({"arm": arm, "saved": case["saved"], "states": states})
    for injected in lab.RULES:
        if lab.identify(traces[injected]) != injected:
            raise ValueError("Unrecognised or ambiguous reproduction")
    return {
        "browser": raw["browser"],
        "digest": lab.fingerprint(archive, config, traces),
        "traces": traces,
    }


def run():
    archive, config = lab.setup()
    out = subprocess.run(
        ["node", str(lab.DRIVER)],
        input=json.dumps(config),
        text=True,
        capture_output=True,
        timeout=120,
        check=True,
        env={
            k: os.environ[k]
            for k in ("HOME", "PATH", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH")
            if k in os.environ
        },
    )
    return validate(archive, config, json.loads(out.stdout))


if __name__ == "__main__":
    data = run()
    temp = lab.ARTIFACT.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(lab.ARTIFACT)
    print(
        f"Chromium {data['browser']} · {sum(map(len, data['traces'].values()))} local visits · {len(data['traces'])} patterns recovered"
    )

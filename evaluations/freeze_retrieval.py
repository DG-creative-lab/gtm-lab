"""Create the first prospective test before collection. Never overwrite a forecast."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from gtm_lab.plugins.ai_visibility import retrieval as model
from gtm_lab.plugins.ai_visibility import validation as test

FRAMES = [
    (
        "After supper",
        "I’m in the UK and I use a Nespresso Original. I’d like a decaf espresso after supper. I’m looking for one box of 10 pods for less than £6 before postage, as a one-off purchase.",
        "I’d prefer something I can compost at home.",
        "Which three would you recommend, in order? Please give the exact products, UK prices and buying links.",
    ),
    (
        "Evening coffee",
        "Could you help me find decaffeinated capsules for an evening coffee? I have an Original Nespresso machine and live in the UK. I only want to try a single 10-pack, under £6 excluding delivery, with no subscription.",
        "Home-compostable capsules would be a plus.",
        "Please rank your three best options and include a UK link and price for each.",
    ),
]


def create():
    panel = json.loads(model.PANEL.read_text())
    offers = panel["offers"]
    questions = []
    for i, home in [(0, False), (0, True), (1, True), (1, False)]:
        title, start, cue, end = FRAMES[i]
        label = "Home composting" if home else "Original"
        prompt = " ".join(filter(None, [start, cue if home else "", end]))
        questions.append(
            {
                "id": f"holdout-v1-{len(questions) + 1}",
                "label": f"{title} · {label}",
                "prompt": prompt,
                "home": home,
                "pair": i + 1,
                "predictions": {
                    key: model.rank(offers, rules, home)[:3]
                    for key, (_, rules) in model.POLICIES.items()
                },
            }
        )
    return {
        "version": 1,
        "champion": "channel",
        "protocol": "Fresh signed-out ChatGPT Search, UK prompt. First answer only. No retries or prompt changes.",
        "primary": "Exact named product in the same organic position. Three slots per prompt. Unknown, duplicate and missing cards miss. Withhold final scores until all four prompts have reviewed answers.",
        "secondary": "Top-three product overlap, first position, exact positions with panel destination, and House Decaf top-three presence agreement. Keep out-of-panel recommendations as misses.",
        "strategies": {
            k: {"name": name, "rules": [*rules, "price", "id"]}
            for k, (name, rules) in model.POLICIES.items()
        },
        "patterns": model.NAMES,
        "panel_date": panel["reviewed"],
        "offers": {o["id"]: o for o in offers},
        "files": {
            Path(m.__file__).name: sha256(Path(m.__file__).read_bytes()).hexdigest()
            for m in (model, test)
        },
        "questions": questions,
    }


if __name__ == "__main__":
    payload = {**create(), "sealed_at": datetime.now(UTC).isoformat()}
    with test.LOCK.open("x") as out:
        json.dump({**payload, "digest": test.digest(payload)}, out, indent=2, ensure_ascii=False)
        out.write("\n")
    print(payload["sealed_at"], test.digest(payload))

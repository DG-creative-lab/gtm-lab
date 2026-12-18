"""Reproduce the original study from the sealed trace, without browser access."""

import json

from evaluations.blind_score import ROOT, frozen
from gtm_lab.plugins.ai_visibility.experiments.landing import analyse

TRACE = ROOT / "evaluations/landing_run.json"
DIGEST = "41b60541da6982c6f924d04d41dd040b1008f3a9398c3895a61cad5d6bf8bee8"
OUTPUT = ROOT / "frontend/public/landing-study.json"


def replay():
    return analyse(frozen(TRACE, DIGEST), archived=True)


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(replay(), indent=2, ensure_ascii=False) + "\n")

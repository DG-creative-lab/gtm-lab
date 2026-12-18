"""Shared frozen-input loader retained for downstream studies."""

import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "data/examples/blind-brief.json"


def frozen(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Frozen evaluation input changed")
    return json.loads(raw)

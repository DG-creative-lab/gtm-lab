"""Offline controls for the merchant comparison. No credentials or external traffic."""

import asyncio
import json
from io import StringIO

import pytest

from evaluations.knowledge_score import read
from evaluations.merchant_challenge import ASK, FORMAT, cases
from evaluations.merchant_score import RUN, grade
from evaluations.skill_comparison import WithoutSkills, exercise
from gtm_lab.plugins.ai_visibility.plugin import Visibility


def test_merchant_evidence_survives_skill_switch(tmp_path):
    out = StringIO()
    asyncio.run(
        exercise(
            out,
            None,
            cases(tmp_path),
            {"lean": Visibility, "off": WithoutSkills},
            {k: ("lean", "off") for k in ASK},
            {k: q + FORMAT for k, q in ASK.items()},
        )
    )
    rows = [json.loads(line) for line in out.getvalue().splitlines()]
    assert len(rows) == 6
    for lean, control in zip(rows[::2], rows[1::2], strict=True):
        assert lean["inputs"] == control["inputs"]
        assert lean["tools"] == control["tools"] == ["discover_sources", "verify_coverage"]
        assert lean["observations"] == control["observations"]
        assert lean["skills"] == ["digital_coverage"] and not control["skills"]
        assert lean["references"] == lean["tools"] and not control["references"]


def test_merchant_trace_controls():
    rows = read(RUN)
    scores = grade(rows)
    assert set(scores) == {"prior", "lean", "off"}
    for change in (
        {"inputs": "different"},
        {"skills": ["digital_coverage"]},
        {"observations": []},
        {"requests": 6},
    ):
        invalid = rows.copy()
        invalid[2] = invalid[2] | change
        with pytest.raises(ValueError):
            grade(invalid)
    invalid = [r | {"answer": "UNSUPPORTED"} for r in rows]
    assert not any(result[k] for result in grade(invalid).values() for k in ASK)

"""The benchmark must remain separate from the operator's evidence."""

import asyncio
import json

import pytest

from agent_workspace.bootstrap import default_plugin
from evaluations.terra import CASES, ROOT, benchmark, run


def test_fixture_does_not_change_campaign_or_merge_records():
    plugin = benchmark()
    sample = plugin.coverage([])
    assert sample["reviewed"] == 12
    assert sample["planned"] == 24
    assert {row["surface"] for row in sample["rows"]} == {"Surface A", "Surface B"}
    with pytest.raises(ValueError, match="empty store"):
        plugin.coverage([{"slot": "UK-01"}])
    assert default_plugin().coverage([])["reviewed"] == 0


def test_dry_run_never_reports_live_usage(tmp_path):
    output = tmp_path / "dry.json"
    report = asyncio.run(run(None, output))
    assert report == json.loads(output.read_text())
    assert report["model"] == "offline" and report["synthetic"]
    assert len(report["runs"]) == len(CASES)
    for row in report["runs"]:
        assert row["calls"] == []
        assert row["missing"] == [t for t in row["expected"] if t not in row["tools"]]


def test_public_snapshot_matches_the_benchmark():
    data = json.loads((ROOT / "frontend/public/terra-evaluation.json").read_text())
    assert data["synthetic"] and data["coverage"] == benchmark().coverage([])
    for row, (role, _, text, expected) in zip(data["runs"], CASES, strict=True):
        assert (row["role"], row["question"], row["expected"]) == (role, text, expected)
        assert row["missing"] == [t for t in expected if t not in row["tools"]]
        for step, call in enumerate(row["calls"], 1):
            assert call["step"] == step and call["model"].startswith(data["model"])
            assert call.keys() <= {
                "model",
                "step",
                "elapsed_ms",
                "input",
                "output",
                "reasoning",
                "cached",
                "summary",
            }

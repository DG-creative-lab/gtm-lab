"""Three isolated agent tasks. Compare tool choice, evidence and live commentary separately."""

import argparse
import asyncio
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.adapters.models import live, offline
from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import validation
from gtm_lab.server import personal_key
from gtm_lab.workspace.settings import SEED

CASES = (
    "Which competitors should we track for the UK decaf ten-pack? Build a competitor list without assuming any brands. Pick four comparisons and explain the selection. Name all newly reviewed products too.",
    "Which new merchant listings need verification before we can rank them? Is a broad Nespresso claim and a promotional price enough for Original? Explain the evidence gap.",
    "Does expanding the catalogue improve predictions for ChatGPT? Compare eligible products, name recognition and exact positions for the leading rule in the earlier answers. Can we claim better performance on unseen questions?",
)


def seed(store, study):
    """Only the published product extract, in a disposable evaluation database."""
    cards = json.loads(Path(__file__).with_name("chatgpt-holdout-v1-cards.json").read_text())
    wave = validation.frozen()
    for q in wave["questions"]:
        row = cards[q["id"]]
        store.add(
            {
                "slot": "field:" + q["id"],
                "task": q["id"],
                "origin": "validation",
                "revision": study.revision,
                "forecast": wave["digest"],
                "prompt": q["prompt"],
                "surface": validation.SURFACE,
                "track": validation.TRACK,
                "observed_at": row["at"],
                "matches": [
                    {
                        "quote": c["name"],
                        "link": c["url"],
                        "rank": i,
                        "pick": i == 1,
                        "role": "Recommended",
                    }
                    for i, c in enumerate(row["organic"], 1)
                ],
            }
        )


def checks(index, result):
    tools = [event["tool"] for event in result["events"]]
    skills = [s["id"] for s in result["skills"]]
    final = result.get("report", {}).get("candidates", {})
    expected = ["discover_candidates"] + (["compare_candidate_coverage"] if index == 2 else [])
    tests = {
        "complete": result["status"] == "complete",
        "tools": tools == expected,
        "skills": "candidate_discovery" in skills
        and (index != 2 or "retrieval_coverage" in skills),
    }
    if index == 0:
        tests["selection"] = set(final.get("shortlist", [])) == {
            "Eden Project",
            "Nescafé Farmers Origins Colombia Decaf",
            "Torrié Decaf",
            "Nespresso Volluto",
        }
        tests["products"] = {p["id"] for p in final.get("products", [])} == {
            "lor",
            "nescafe",
            "lavazza",
            "chimney",
        }
    if index == 1:
        tests["hold"] = {p["id"] for p in final.get("products", []) if p["hold"]} == {"chimney"}
    if index == 2:
        replay = final.get("replay", {})
        primary = next((r for r in replay.get("runs", []) if r["id"] == "channel"), {})
        tests["coverage"] = replay.get("expanded") == {"recognised": 12, "eligible": 11}
        tests["rank"] = all(
            primary.get(arm, {}).get("exact") == 4 for arm in ("original", "expanded")
        )
        tests["withheld"] = "fresh" in final and "runs" not in final["fresh"]
    answer = result.get("commentary", "")
    if result["origin"] == "model":
        patterns = [
            [r"lavazza", r"l['’ ]or", r"nescaf", r"chimney", r"torri", r"volluto", r"eden"],
            [
                r"chimney",
                r"original",
                r"verify|check|hold|unconfirm|exclude|unclear|missing|confirm",
                r"sale|discount|promo|£4\.55",
            ],
            [
                r"5\s*/\s*12|5 of 12",
                r"11\s*/\s*12|11 of 12",
                r"4\s*/\s*12|4 of 12",
                r"replay|retrospective|in.sample",
                r"pending|incomplete|withheld|no fresh|unseen|not yet",
            ],
        ][index]
        tests["commentary_signals"] = all(
            re.search(pattern, answer, re.IGNORECASE) for pattern in patterns
        )
    return {
        "tools": tools,
        "skills": skills,
        "checks": tests,
        "commentary": answer,
        "error": result.get("error"),
    }


async def run(model=None, output=None):
    plugin = default_plugin()
    results = []
    with TemporaryDirectory() as folder:
        for i, text in enumerate(CASES):
            store = SQLiteStore(Path(folder) / f"{i}.db", seed=SEED)
            store = store.scoped(SEED.id, store.create_chat(str(i)))
            if i == 2:
                seed(store, plugin.study)
            before = store.captures()
            result = await Harness(plugin, store, offline).ask(
                str(i), Question(text=text, case="B"), model, route="personal" if model else None
            )
            row = checks(i, result)
            row.update(question=text, model=result["model"], calls=len(result.get("calls", [])))
            row["checks"]["read_only"] = before == store.captures()
            results.append(row)
            print(i + 1, row["tools"], row["checks"], row["error"], flush=True)
            if output:
                output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
            if row["error"] and model:
                break
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    model = None
    if args.allow_paid:
        key = personal_key()
        if not key or not args.output:
            parser.error("Paid runs require the personal connection and a new local output path.")
        args.output.touch(exist_ok=False)
        model = live("openai", key=key)
    results = asyncio.run(run(model, args.output))
    if len(results) != len(CASES) or not all(all(row["checks"].values()) for row in results):
        raise SystemExit(1)

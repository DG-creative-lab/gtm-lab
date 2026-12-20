"""Pair each synthetic campaign with and without the analyst skill catalogue."""

import argparse
import asyncio
import json
import os
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from gtm_lab.adapters.models import live, offline
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility.plugin import Visibility

from .knowledge_trial import LIVE, GuardedModel, record, scenarios

# Alternate which side sees the prompt first. No scores or previous answers enter a turn.
ORDER = (("original", "on"), ("other", "off"), ("revised", "on"))


class WithoutSkills(Visibility):
    """Evaluation-only control. Keep evidence, domain instructions and permissions intact."""

    skills = ()
    instructions = "\n".join(
        line
        for line in Visibility.instructions.splitlines()
        if not line.startswith(
            ("Match the question to the skill descriptions.", "Use load_capability ")
        )
    ).replace("four calls including skill loads", "four calls")

    def tools(self, question, reviewed):
        return [replace(tool, skill=None) for tool in super().tools(question, reviewed)]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def prepare(view, question, variant):
    plugin = load_plugin(view)
    if plugin.study.merchant:
        raise ValueError("Only shared campaign tools are eligible")
    plugin = variant(plugin.study)
    fresh = view.scoped(view.project, view.create_chat("Paired trial"))
    if fresh.history():
        raise ValueError("Each trial needs an empty chat")
    captures = fresh.captures()
    fingerprint = digest(
        [
            question.model_dump(),
            plugin.context(question),
            view.snapshot(),
            plugin.study.board.stamp,
            captures,
            [(t.name, t.description) for t in plugin.tools(question, captures)],
        ]
    )
    return Harness(plugin, fresh, offline), fingerprint


def usage(result):
    calls = result.get("calls", [])
    return {
        k: sum(c[k] for c in calls) if calls and all(c[k] is not None for c in calls) else None
        for k in ("input", "output", "cached")
    }


async def exercise(out, model, views, plugins, order, prompts):
    # Each condition shares one twelve-request guard across all its turns.
    models = {k: GuardedModel(model) if model is not None else None for k in plugins}
    for name, arms in order.items():
        if len(arms) != len(plugins) or set(arms) != set(plugins):
            raise ValueError("Every condition must occur once per case")
        question = Question(text=prompts[name])
        pair = {arm: prepare(views[name], question, plugins[arm]) for arm in arms}
        if len({stamp for _, stamp in pair.values()}) != 1:
            raise ValueError("Campaign inputs or available evidence tools differ")
        for arm in arms:
            engine, fingerprint = pair[arm]
            guard = models[arm]
            if guard:
                guard.scenario = name
                before = guard.sent
            result = await engine.ask(
                str(uuid4()), question, guard, route="openai" if guard else "offline"
            )
            row = {
                "case": name,
                "arm": arm,
                "inputs": fingerprint,
                **record(result),
                "observations": [digest(e["result"]) for e in result["events"]],
                "requests": guard.sent - before if guard else result.get("requests"),
                "blocked": guard.blocked if guard else 0,
                "tokens": usage(result),
            }
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
            if guard and (guard.blocked or result["status"] != "complete"):
                raise RuntimeError("Stopped before the next trial. Retain the partial comparison.")


async def compare(out, model=None):
    plugins = {"on": Visibility, "off": WithoutSkills}
    order = {name: (first, "off" if first == "on" else "on") for name, first in ORDER}
    with TemporaryDirectory() as folder:
        await exercise(out, model, scenarios(Path(folder)), plugins, order, LIVE)


def launch(trial):
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", metavar="NEW_JSONL", type=Path)
    output = parser.parse_args().live
    if not output:
        asyncio.run(trial(sys.stdout))
        return
    from gtm_lab.server import personal_key

    key = personal_key() or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Personal connection unavailable.")
    with output.open("x", encoding="utf-8") as out:
        asyncio.run(trial(out, live("openai", key=key)))


if __name__ == "__main__":
    launch(compare)

"""Procedure discovery runs locally and can only disclose a current reviewed revision."""

import asyncio
import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from evaluations.knowledge_trial import ask
from evaluations.procedure_trial import workspace
from evaluations.semantic_discovery import approve, run
from gtm_lab.adapters.minilm import ASSETS, ROOT, MiniLM
from gtm_lab.adapters.models import offline
from gtm_lab.bootstrap import load_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.knowledge_base.procedures import Approval, Edit
from gtm_lab.plugins.ai_visibility.procedure_tasks import choose

local_model = pytest.mark.skipif(
    not all((ROOT / name).is_file() for name in ASSETS), reason="Run make semantic-model"
)


def persist(view, edit):
    view.approve_procedure(Approval(**view.preview_procedure(edit), approved=True))


class Scores:
    """Control trigger similarities independently of the generic task descriptions."""

    def __init__(self, **values):
        self.values = values
        self.seen = []

    def similarities(self, query, descriptions):
        self.seen += descriptions
        return [self.values.get(s, 0.01) for s in descriptions]


def turn(view, text, *, selected=None, model=None, encoder=None):
    chat = view.scoped(view.project, view.create_chat("Trial"))
    plugin = load_plugin(chat)
    if encoder:
        plugin.procedure_encoder = encoder
    query = Question(text=text, procedure_digest=selected)
    return asyncio.run(Harness(plugin, chat, offline).ask(str(uuid4()), query, model))


def test_inference_uses_only_winning_metadata_and_discloses_one_body(tmp_path):
    train, review = workspace(tmp_path / "a.db", "Oriole")
    record = approve(train, "offers")
    default = record.draft.model_copy(update={"trigger": "Default marker"})
    persist(train, record.model_copy(update={"sku": None, "draft": default}))
    approve(train, "identity")
    scores = Scores(**{record.draft.title + ". " + record.draft.trigger: 0.84})
    packets = []

    def reply(messages, info):
        packets.append(str(messages))
        if len(messages) == 1:
            return ModelResponse(parts=[ToolCallPart("check_sources", {})])
        return ModelResponse(parts=[TextPart("Checked")])

    result = turn(review, "What about Tuesday?", model=FunctionModel(reply), encoder=scores)
    assert result["procedure_match"] == "semantic"
    assert result["procedure"]["task"] == "offers"
    assert "trigger" not in result["procedure"] and "checklist" not in result
    assert not any("desk" in s or "Default marker" in s for s in scores.seen)
    assert "offers desk" in packets[0]
    assert "identity desk" not in str(packets) and "Catalogue duplicates" not in str(packets)


def test_tie_pauses_before_dispatch_and_choice_is_bound_to_revision(tmp_path):
    train, review = workspace(tmp_path / "a.db", "Oriole")
    identity = approve(train, "identity")
    offer = approve(train, "offers")
    query = "Could you help with Tuesday?"
    scores = Scores(
        **{e.draft.title + ". " + e.draft.trigger: v for e, v in [(identity, 0.67), (offer, 0.65)]}
    )
    sent = []

    def blocked(*args):
        sent.append(args)
        raise AssertionError

    result = turn(review, query, encoder=scores, model=FunctionModel(blocked))
    assert result["status"] == "incomplete" and not result["events"]
    a, b = result["procedure_choices"]
    assert set(a) == {"task", "title", "digest", "revision"}
    assert [a["task"], b["task"]] == ["identity", "offers"]
    assert "procedure" not in result
    selected = b["digest"]
    accepted = turn(review, query, selected=selected)
    assert accepted["procedure_match"] == "selected"
    assert accepted["checklist"]["task"] == "offers"
    _, foreign = workspace(tmp_path / "b.db", "Oriole")
    approve(foreign, "offers")
    persist(train, offer.model_copy(update={"expected": 1, "draft": None}))
    for view in [review, foreign]:
        stale = turn(view, query, selected=selected, model=FunctionModel(blocked))
        assert stale["status"] == "incomplete" and "procedure" not in stale
        assert "no longer available" in stale["message"]
    assert not sent


def test_revoke_while_encoding(tmp_path):
    train, review = workspace(tmp_path / "a.db", "Oriole")
    item = approve(train, "identity")

    class Revoke:
        def similarities(self, query, descriptions):
            persist(train, item.model_copy(update={"expected": 1, "draft": None}))
            return [0.1] * len(descriptions)

    result = turn(review, "Do the barcodes match?", encoder=Revoke())
    assert result["status"] == "incomplete" and "changed" in result["message"]
    assert "checklist" not in result and not result["events"]


def test_missing_or_corrupt_model_uses_bounded_keyword_fallback(tmp_path):
    entries = {
        k: {"title": k, "trigger": "Example", "exception": "Example"}
        for k in ["identity", "offers"]
    }
    for model in (MiniLM(tmp_path), Scores(Example=float("nan"))):
        assert choose("Hello", "chat", entries, model).task is None
        assert choose("Check price and barcode", "chat", entries, model).choices == (
            "identity",
            "offers",
        )
        result = choose("Check the price", "chat", entries, model)
        assert result.method == "fallback" and result.task == "offers"
    (tmp_path / "tokenizer.json").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Invalid model asset"):
        MiniLM(tmp_path).similarities("query", ["doc"])
    assert choose("Price", "selection", entries, Scores()).task == "identity"


@local_model
def test_author_approve_paraphrase_revise_revoke(tmp_path):
    train, review = workspace(tmp_path / "a.db", "Oriole")
    query = "Are these two listings the same item?"
    answer = asyncio.run(
        ask(
            train,
            "Draft a procedure: When two catalogue entries look like duplicates, ask the Oak desk.",
        )
    )
    proposal = answer["proposal"]
    assert proposal["draft"]["task"] == "identity"
    assert "procedure" not in turn(review, query)
    item = Edit(**proposal, task="identity", expected=0, source=answer["id"])
    persist(train, item)
    result = turn(review, query)
    assert result["procedure_match"] == "semantic" and "Oak desk" in str(result["checklist"])
    updated = item.draft.model_copy(update={"steps": ["Ask the Birch desk."]})
    persist(train, item.model_copy(update={"expected": 1, "source": None, "draft": updated}))
    result = turn(review, query)
    assert result["procedure"]["revision"] == 2 and result["checklist"]["steps"] == updated.steps
    persist(train, item.model_copy(update={"expected": 2, "source": None, "draft": None}))
    assert "procedure" not in turn(review, query)


@local_model
def test_replay_frozen_discovery_comparison():
    saved = Path(__file__).parents[1] / "evaluations/semantic_discovery_run.json"
    baseline = json.loads(saved.read_text())
    current = asyncio.run(run())
    # Small quantization differences across CPUs must never turn a miss into wrong advice.
    assert current["version"] == baseline["version"]
    for actual, recorded in zip(current["cases"], baseline["cases"], strict=True):
        assert actual["question"] == recorded["question"]
        assert actual["keyword"] == recorded["keyword"]
        assert actual["discovery"] in {recorded["expected"], recorded["discovery"]}
    assert current["correct"]["discovery"] >= baseline["correct"]["discovery"]


@local_model
def test_custom_trigger_is_independent_of_the_other_candidates():
    model = MiniLM()
    query = "Our till shows a different total every Tuesday."
    rule = "Calendar anomaly. When the till prints the wrong total on Tuesdays."
    [single] = model.similarities(query, [rule])
    together = model.similarities(query, ["unrelated " * 300, rule])
    assert single == pytest.approx(together[1])
    entry = {
        "title": "Calendar anomaly",
        "trigger": "When the till prints the wrong total on Tuesdays.",
        "exception": "Only exclude wholesale transactions.",
    }
    assert choose(query, "chat", {"offers": entry}, model).method == "semantic"


@pytest.mark.parametrize(
    "mode,selected", [("chat", None), ("chat", "abc"), ("autonomous", None), ("research", None)]
)
def test_exception_applies_even_to_forced_routes_and_missing_encoder(tmp_path, mode, selected):
    entry = {
        "title": "Link review",
        "digest": "abc",
        "trigger": "Unexpected checkout selection",
        "exception": "Exclude auction sellers.",
    }
    prompt = "The landing page selects another size. This is an auction seller. Can we proceed?"
    for encoder in (Scores(), MiniLM(tmp_path)):
        match = choose(prompt, mode, {"destination": entry}, encoder, selected)
        assert match.method == "exception" and match.task is None
        for replacement in ("is not an", "isn't an", "isn’t an"):
            negated = prompt.replace("is an", replacement)
            assert (
                choose(negated, mode, {"destination": entry}, encoder, selected).task
                == "destination"
            )


@pytest.mark.parametrize("separator", ["-", "‐", "‑", "–", "—", " "])
def test_pasted_dash_does_not_bypass_explicit_exclusion(separator):
    entry = {
        "title": "Product check",
        "trigger": "Check the barcode",
        "exception": "Exclude second-hand items.",
    }
    encoder = Scores(**{"Product check. Check the barcode": 0.9})
    category = f"second{separator}hand"
    for noun in ("item", "items"):
        text = f"Check the barcode of {category} {noun}."
        assert choose(text, "chat", {"identity": entry}, encoder).method == "exception"
    for text in (
        f"Check the barcode. It is not a {category} item.",
        "Check the barcode of a new item.",
    ):
        assert choose(text, "chat", {"identity": entry}, encoder).task == "identity"


def test_excluded_winner_cannot_route_to_runner_up():
    records = {
        "identity": {"title": "Codes", "trigger": "Unclear", "exception": "Exclude gift sets."},
        "offers": {"title": "Prices", "trigger": "Unclear", "exception": "Staff purchases."},
    }
    encoder = Scores(**{"Codes. Unclear": 0.86, "Prices. Unclear": 0.59})
    assert choose("This is a gift set.", "chat", records, encoder).method == "exception"
    assert (
        choose("Check barcode and price for a gift set.", "chat", records, encoder).task == "offers"
    )
    assert (
        choose("A gift set, but not a gift set for resale.", "chat", records, encoder).method
        == "exception"
    )

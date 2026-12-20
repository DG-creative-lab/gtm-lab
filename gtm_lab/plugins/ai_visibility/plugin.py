"""Bind one installed AI Visibility plugin to a single campaign."""

from hashlib import sha256

from . import decisions, reassessment, replication
from .candidate_coverage import overview as candidates_overview
from .catalogue import (
    INSTRUCTIONS,
    MANIFEST,
    PILOT_INSTRUCTIONS,
    SHARED_MANIFEST,
    SHARED_SKILLS,
    SHARED_TOOLS,
    SKILLS,
)
from .collection import tasks
from .competitors import intelligence
from .discoverability import overview as experiment_overview
from .domain.study import Study
from .evaluators.answers import LESSONS, assess_output
from .evaluators.coverage import coverage
from .experiments import variant_probe
from .experiments.interventions import overview as intervention_overview
from .feedback import workspace_board
from .holdout import overview as validation_overview
from .intent import overview as intent_overview
from .investigation import review as review_investigation
from .merchant import readiness, revision
from .planning import execution_plan
from .procedure_tasks import TOPICS, choose
from .protocols import overview as protocol_overview
from .recommendations import compare
from .retrieval import overview as retrieval_overview
from .routing import route
from .tools.registry import bind


class Visibility:
    def discover_procedure(self, text, mode="chat", *, authoring=False, selected=None):
        entries = self.procedures.candidates()
        if authoring:
            entries = {
                k: entries.get(k, {"title": k, "trigger": "", "exception": ""}) for k in TOPICS
            }
        return choose(text, mode, entries, self.procedure_encoder, selected)

    lessons = LESSONS
    manifest = SHARED_MANIFEST
    skills = SHARED_SKILLS
    instructions = INSTRUCTIONS

    def __init__(self, study: Study):
        self.study = study
        if study.merchant:
            self.manifest, self.skills = MANIFEST, SKILLS
            self.instructions = self.instructions + "\n\n" + PILOT_INSTRUCTIONS
        fingerprint = sha256(
            (
                study.revision
                + study.board.stamp
                + revision(study.merchant)
                + decisions.digest(study.decisions)
                + "".join(
                    sorted(
                        row["id"]
                        + (
                            row["investigation"]["id"]
                            if row.get("investigation", {}).get("status") == "complete"
                            else ""
                        )
                        for row in study.experiments
                        if row["status"] in {"accepted", "complete"}
                    )
                )
                + self.instructions
                + self.manifest.model_dump_json()
            ).encode()
        )
        self.version = f"{MANIFEST.id}.v{MANIFEST.version}/{fingerprint.hexdigest()}"

    def route(self, question, observations, previous=None):
        tool = route(self.study, question, observations, previous)
        if tool and not self.study.merchant and tool not in SHARED_TOOLS:
            # Explain the boundary without loading an unrelated study or its guidance.
            return None if observations else "resolve_research_scope"
        return tool

    def assess_output(self, events, answer, *, question=None):
        return assess_output(events, answer, dataset=self.study.data.brief.get("dataset", ""))

    def context(self, question):
        context = self.study.context(self.study.case_for(question.case))
        if question.evidence:
            context = {
                **context,
                "approved_question": self.study.plan[question.evidence.slot]["prompt"],
            }
        return context

    def tools(self, question, reviewed):
        tools = self.manifest.tools
        if question.evidence:
            tools = [tool for tool in tools if tool.id == "inspect_responses"]
        return bind(self.study, question, reviewed, tools)

    def coverage(self, entries):
        return coverage(self.study, entries)

    def overview(self, entries):
        """Public catalogue and study data for the workspace and evidence views."""
        board = workspace_board(self.study, entries, self.study.board)
        comparison = intelligence(self.study, entries, board["feedback"])
        evidence = intent_overview(self.study)
        impact = intervention_overview(self.study, evidence)
        matched = compare(self.study, entries)["comparison"]
        protocol = replication.report(self.study, entries, comparison=matched).get("replication")
        review = (
            reassessment.report(
                self.study, entries, comparison=matched, protocol=protocol, replay=board["feedback"]
            )
            if protocol and protocol.get("rounds")
            else {}
        )
        return {
            "candidates": candidates_overview(self.study, entries),
            "validation": validation_overview(self.study, entries),
            "interventions": impact,
            "decision": decisions.overview(self.study, entries, comparison, impact),
            "simulation": retrieval_overview(self.study, entries, evidence),
            "intent": evidence,
            "experiment": experiment_overview(
                self.study, entries, comparison["observations"] if comparison else []
            ),
            "tasks": tasks(self.study),
            "experiments": [review_investigation(row) for row in self.study.experiments],
            "discovery": board,
            "protocols": protocol_overview(self.study.merchant),
            "merchant": readiness(self.study),
            "competition": comparison,
            "campaign": self.study.data.model_dump(mode="json"),
            "plugin": self.manifest.model_dump(exclude={"tools"}),
            "tools": [t.model_dump() for t in self.manifest.tools],
            "knowledge": self.study.knowledge,
            "revision": self.study.revision,
            "coverage": self.coverage(entries),
            "comparison": matched,
            "replication": protocol,
            "contentReview": (self.study.merchant or {}).get("content_review"),
            "reassessment": review.get("reassessment"),
            "probe": variant_probe.select(self.study, review["reassessment"])
            if review.get("reassessment")
            else None,
            "strategy": execution_plan(self.study.data)
            if self.study.data.brief.get("platforms")
            else None,
            "plan": self.study.plan,
            "entries": entries,
        }

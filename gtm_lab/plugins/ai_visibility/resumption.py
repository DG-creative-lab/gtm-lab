"""Reconcile the last saved investigation with current, project-scoped evidence."""

from gtm_lab.harness.ports import Question

from . import objectives
from .programme import LABELS, Programme, basis

QUESTION = "Resume this investigation using the latest saved evidence. Check only new, changed or deferred questions and show what still needs review."
GUIDE = """Resume a saved investigation. Only the listed local checks are available. Select the most informative order within the shared allowance. Carry-over is managed by the host. Never repeat an earlier check unless offered for changed evidence. No web access. Finish when no tools remain. Use decision report with remaining [] and cite all tool IDs observed in THIS turn exactly once."""


def inspect_head(plugin, rows, head):
    """Opening a chat can compute a preview. It can never start a turn."""
    if not head:
        return None
    summary = {"id": head["id"], "at": head["created"], "ready": []}
    if head["blocked"]:
        message = (
            "An operation is unfinished. Inspect it before starting another run."
            if not head["result"]
            else "Review the earlier plan or report marked for revision before continuing."
        )
        return {
            **summary,
            "message": message,
            **({"recovery": head["recovery"]} if head.get("recovery") else {}),
            **({"discardable": True} if head.get("discardable") else {}),
        }
    try:
        mission = Resume(plugin, Question(text=QUESTION, case=head["result"]["case"]), rows, head)
    except ValueError:
        return {
            **summary,
            "message": "The campaign or checkpoint changed. Prepare new research priorities.",
        }
    return {**summary, **mission.preview(), "question": QUESTION, "snapshot": mission.snapshot}


class Resume(Programme):
    mode = "resume"
    handbook = GUIDE

    def __init__(self, plugin, question, rows, head):
        previous = head["result"]
        if head["blocked"] or not previous or question.case != previous["case"]:
            raise ValueError("This investigation is not available for this shopper.")
        trace = previous["autonomy"]
        mission = objectives.ObjectiveMission(plugin, question, rows)
        for name, tool in mission.tools.items():
            mission.observe(name, tool.call())
        gaps = mission.gaps()
        state = trace.get("checkpoint")
        if state is None:
            if trace["snapshot"] != mission.snapshot or previous["status"] != "complete":
                raise ValueError("Legacy evidence cannot be reconciled.")
        elif (
            state["version"] != 1
            or state["campaign"] != plugin.study.revision
            or state.get("procedures") != getattr(plugin.study, "procedure_revision", None)
        ):
            raise ValueError("Start a fresh agenda for the amended campaign.")
        old = (
            previous["report"]["programme"]["items"]
            if previous["status"] == "complete"
            else state["partial"]
        )
        prior = {item["key"]: item for item in old}
        self.retired = [LABELS[k] for k in prior if k not in gaps]
        # Retain prior order within the current dependency graph. A new gate
        # can precede every earlier priority, even for a different shopper.
        agenda = {}
        while len(agenda) < len(gaps):
            key = next(
                k
                for k in dict.fromkeys([*prior, *gaps])
                if k in gaps and k not in agenda and set(gaps[k]["requires"]) <= agenda.keys()
            )
            agenda[key] = gaps[key]
        self.carried = {}
        current = basis(mission, agenda)
        before = state["basis"] if state else current
        self.reasons = {}
        for k, item in agenda.items():
            prior_item = prior.get(k)
            if item["requires"]:
                continue
            if not prior_item:
                why = "New question"
            elif prior_item["status"] == "Waiting":
                why = "Prerequisite cleared"
            elif prior_item["status"] == "Deferred":
                why = "Previously deferred"
            elif before.get(k) != current[k]:
                why = "Evidence changed"
            else:
                self.carried[k] = {
                    **prior_item,
                    "source": prior_item.get("source", head["id"]),
                    "saved_at": prior_item.get("saved_at", head["created"]),
                }
                continue
            self.reasons[k] = why
        self.configure(mission, agenda, head["id"], 0, None, skip=self.carried)
        self.run_scope["snapshot"] = mission.snapshot
        self.context["why_now"] = {"saved_" + k: v for k, v in self.reasons.items()}
        self.context["previous_checks_retained"] = len(self.carried)

    def preview(self):
        return {
            "ready": [{"label": LABELS[k], "reason": v} for k, v in self.reasons.items()],
            "carried": len(self.carried),
            "retired": self.retired,
            "waiting": [LABELS[k] for k, v in self.agenda.items() if v["requires"]],
            "message": (
                "Only the listed questions will be checked against saved evidence."
                if self.ready
                else "No new local checks. Review open findings or add evidence to continue."
            ),
        }

    def detail(self, key):
        if key in self.carried:
            return self.carried[key]
        row = super().detail(key)
        if key in self.reasons:
            row["reason"] = self.reasons[key]
        return row

    def conclude(self, code, evidence):
        report = super().conclude(code, evidence)
        if report is None:
            return None
        data = report["programme"]
        data["retired"] = self.retired
        data["retained"] = len(self.carried)
        report["title"] = "Research update"
        report["answer"] = (
            f"New checks · {data['checked']}. Earlier findings kept for context · {len(self.carried)}. No public page requests or campaign changes."
        )
        return report

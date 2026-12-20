"""Run-local, payload-free trace, workflow checks and optional plugin assessment."""

from time import monotonic

VERSION = "workflow-1"


class Trace:
    def __init__(self, emit):
        self.emit = emit
        self.started = monotonic()
        self.steps = []

    def mark(self, kind, label):
        self.steps.append(
            {"kind": kind, "label": label, "ms": round((monotonic() - self.started) * 1000)}
        )

    def __call__(self, event):
        if "call" in event:
            self.mark("model", str(event["call"]["step"]))
        elif "skill" in event:
            self.mark("skill", event["skill"]["id"])
        elif "tool" in event:
            self.mark("tool", event["tool"])
        if self.emit:
            self.emit(event)

    def assess(self, result, plugin, question=None):
        complete = result["status"] == "complete"
        tools = [e["tool"] for e in result["events"]]
        loaded = [s["id"] for s in result.get("skills", [])]
        checks = {
            "completed": complete,
            "evidence": bool(tools),
            "unique_tools": len(tools) == len(set(tools)),
            "unique_skills": len(loaded) == len(set(loaded)),
        }
        self.mark("finish", result["status"])
        output = {"state": "unscored", "notes": [], "lessons": {}}
        if complete and hasattr(plugin, "assess_output"):
            try:
                output = plugin.assess_output(
                    result["events"],
                    result.get("commentary", ""),
                    question=question,
                    **({"decision": result["decision"]} if "decision" in result else {}),
                )
            except Exception:  # noqa: BLE001 - A diagnostic must not erase a successful answer.
                output = {"state": "unavailable", "notes": ["Output check failed."], "lessons": {}}
        return {"version": VERSION, "workflow": checks, "steps": self.steps, "output": output}


def reminders(history, result, catalog):
    """Recall approved guidance from this scoped chat. Never copy reviewer or model prose."""
    found = {}
    for row in history:
        prior = row.get("result") or {}
        code = (row.get("feedback") or {}).get("lesson")
        if not code or code in found or code not in catalog:
            continue
        if any(
            prior.get(k) != result.get(k) for k in ("origin", "case", "route", "model", "plugin")
        ):
            continue
        saved = prior.get("evaluation", {})
        if (
            saved.get("version") == VERSION
            and prior.get("status") == "complete"
            and saved.get("output", {}).get("lessons", {}).get(code) == catalog[code]
        ):
            found[code] = row["id"]
        if len(found) == 2:
            break
    return found

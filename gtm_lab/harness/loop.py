"""Bounded analyst loop. The model selects tools. Only the host publishes their data."""

import json
from collections.abc import Callable
from hashlib import sha256

from pydantic_ai import Agent, ModelRetry, RunContext, Tool, ToolOutput, UsageLimits
from pydantic_ai.exceptions import UsageLimitExceeded

from gtm_lab.adapters.openrouter import OPENROUTER_SPENDING, model_key_limit
from gtm_lab.knowledge_base.procedures import Changed

from . import procedures
from .activity import AnswerPreview, activity_hook
from .evaluation import Trace, reminders
from .memory import recall
from .ports import Plugin, Question, Store
from .skills import TurnSkills, revision


class Harness:
    def __init__(self, plugin: Plugin, store: Store, offline_model: Callable):
        self.plugin = plugin
        self.version = revision(plugin.version, plugin.skills)
        self.offline_model = offline_model
        self.store = store

    async def ask(
        self,
        key: str,
        question: Question,
        model=None,
        *,
        emit=None,
        stream_text=False,
        route=None,
        confirm_new_paid=False,
    ):
        name = model.model_name if model is not None else "offline-policy-v1"
        request = {"question": question.model_dump(), "version": self.version, "model": name}
        if route:
            request["route"] = route
        history = self.store.history(before=key)
        if question.evidence:
            reference = question.evidence.model_dump()
            history = [row for row in history if row["question"].get("evidence") == reference]
        reviewed = self.store.captures()
        evidence = json.dumps({"history": history, "reviewed": reviewed}, sort_keys=True)
        prior = self.store.start(
            key,
            request,
            evidence_digest=sha256(evidence.encode()).hexdigest(),
            confirm_new_paid=confirm_new_paid,
        )
        if prior is not None:
            return prior
        trace = Trace(emit)
        events = []
        schema = (
            self.plugin.reply_schema(question)
            if model is not None and route and hasattr(self.plugin, "reply_schema")
            else None
        )
        preview = (
            AnswerPreview(emit, events, structured=schema is not None)
            if stream_text and emit and model is not None and route
            else None
        )
        result = {
            "id": key,
            "model": name,
            "case": question.case,
            "plugin": self.version,
            "events": events,
            "origin": "model" if model is not None else "offline",
        }
        if route:
            result["route"] = route
        try:
            index = getattr(self.plugin, "procedures", None)
            if (
                hasattr(self.plugin, "discover_procedure")
                and not question.evidence
                and procedures.AUTHOR.match(question.text)
            ):
                try:
                    await procedures.propose(self.plugin, question.text, result, model, trace)
                except ValueError:
                    result.update(
                        status="incomplete",
                        message="Use up to six short instructions without links or credentials.",
                    )
                self.store.finish(key, result)
                return result
            advisory = await procedures.disclose(self.plugin, question, result)
            history = [
                r
                for r in history
                if not (r.get("result") or {}).get("proposal")
                and (r.get("result") or {}).get("procedure") == result.get("procedure")
            ]
            skills = TurnSkills(self.plugin.skills, trace)
            result["skills"] = skills.loads
            result["skill_references"] = skills.reference_loads
            tools = self.plugin.tools(question, reviewed)

            def bind(cap):
                async def call(ctx: RunContext) -> dict:
                    if advisory:
                        index.check()
                    if preview:
                        preview.clear()
                    value = cap.call()
                    events.append({"tool": cap.name, "result": value})
                    trace({"tool": cap.name})
                    skills.after_tool(ctx, cap.name, cap.skill)
                    return value

                return Tool(
                    call,
                    takes_ctx=True,
                    name=cap.name,
                    description=cap.description + (f" Loads {cap.skill}." if cap.skill else ""),
                    sequential=True,
                )

            catalog = getattr(self.plugin, "lessons", {})
            pins = reminders(history, result, catalog) if model and route else {}
            if pins:
                result["reminders"] = pins
            history = [
                row for row in history if (row.get("feedback") or {}).get("verdict") != "revise"
            ]
            recent, context = recall(
                history,
                key=key,
                version=self.version,
                model=model,
                route=route,
                name=name,
                origin=result["origin"],
            )
            if context:
                result["context"] = context
            engine = (
                model
                if model is not None
                else self.offline_model(lambda: self.plugin.route(question, events, context))
            )
            capabilities = skills.capabilities
            if model is not None:
                result["calls"] = []
                capabilities.append(
                    activity_hook(result["calls"], trace, summaries=route in {"personal", "openai"})
                )
            if advisory:
                capabilities.append(procedures.guard(index))
            agent = Agent(
                engine,
                instructions=[
                    self.plugin.instructions,
                    skills.reference_instructions,
                    *([procedures.ADVISORY] if advisory else []),
                ],
                capabilities=capabilities,
                tools=[bind(t) for t in tools],
                output_type=ToolOutput(schema, name="submit_answer") if schema else str,
                retries=1 if route and model else 0,
                model_settings={"max_tokens": 1300, "max_retries": 0, "parallel_tool_calls": False},
            )
            if model is not None and route:

                @agent.output_validator
                def ground(answer):
                    if not events:
                        trace.mark("retry", "Evidence required")
                        raise ModelRetry(
                            "Call a relevant evidence tool with no arguments. Loading guidance alone cannot substantiate an answer."
                        )
                    return answer

            outcome = await agent.run(
                json.dumps(
                    {
                        "question": request["question"],
                        **advisory,
                        "campaign_data": self.plugin.context(question),
                        "recent_turns": recent,
                        **(
                            {"reviewer_method_reminders": [catalog[k] for k in pins]}
                            if pins
                            else {}
                        ),
                        "previous": {k: context[k] for k in ("case", "last_tool")}
                        if context
                        else None,
                    }
                ),
                event_stream_handler=preview.stream if preview else None,
                usage_limits=UsageLimits(request_limit=5, tool_calls_limit=4),
                timeout=65,
            )
            if advisory:
                index.check()
            usage = outcome.usage
            result.update(requests=usage.requests)
            if not events:
                result.update(status="incomplete", message="No evidence tool was selected.")
            else:
                result.update(status="complete", report=events[-1]["result"])
                if schema:
                    result["decision"] = outcome.output.decision.model_dump(mode="json")
                    result["commentary"] = outcome.output.explanation
                elif model is not None and route and outcome.output.strip():
                    result["commentary"] = outcome.output.strip()[:5000]
        except procedures.Clarify as error:
            result.update(status="incomplete", message=str(error))
        except Changed:
            result.update(
                status="incomplete", message="The workspace procedure changed. Start a new turn."
            )
        except UsageLimitExceeded:
            result.update(status="incomplete", message="Tool or request limit reached.")
        except Exception as error:  # noqa: BLE001 - persist only the exception type at the provider boundary
            # Never store transport exceptions, user keys or model output as diagnostic prose.
            result.update(
                status="incomplete",
                message=OPENROUTER_SPENDING
                if model_key_limit(error, route)
                else {
                    401: "The provider declined this key. Check the connection.",
                    429: "Provider quota or rate limit reached. Check the account or switch to offline.",
                    402: "Check your provider credits and spending limit before retrying.",
                    403: "This account cannot use the selected model.",
                    404: "No matching model endpoint. Check provider access or switch to Offline.",
                }.get(getattr(error, "status_code", 0), "Run interrupted. No automatic retry."),
                error=type(error).__name__,
            )
        result["evaluation"] = trace.assess(result, self.plugin, question)
        self.store.finish(key, result)
        return result

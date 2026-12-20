"""Per-request usage and optional provider-authored, displayable summaries."""

from time import monotonic

from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import (
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ToolCallPart,
    ToolCallPartDelta,
)
from pydantic_core import from_json


class AnswerPreview:
    """Only public text after evidence, never tool arguments, thoughts or provider events."""

    def __init__(self, emit, evidence, *, structured=False):
        self.structured = structured
        self.emit = emit
        self.evidence = evidence
        self.length = 0

    def clear(self):
        if self.length:
            self.emit({"reset_preview": True})
            self.length = 0

    def structured_text(self, part):
        # Decode only the public explanation of the designated final output.
        # A partial tool call never counts as a decision or enters storage.
        args = part.args
        if isinstance(args, str):
            try:
                args = from_json(args, allow_partial="trailing-strings")
            except ValueError:
                return ""
        value = args.get("explanation") if isinstance(args, dict) else None
        return value[self.length :] if isinstance(value, str) else ""

    async def stream(self, ctx, events):
        output = None
        async for event in events:
            if not self.evidence:
                continue
            if isinstance(event, PartStartEvent) and isinstance(event.part, ToolCallPart):
                self.clear()
                if not self.structured or event.part.tool_name != "submit_answer":
                    output = None
                    continue
                index, output = event.index, event.part
                text = self.structured_text(output)
            elif self.structured:
                if (
                    output is None
                    or not isinstance(event, PartDeltaEvent)
                    or event.index != index
                    or not isinstance(event.delta, ToolCallPartDelta)
                ):
                    continue
                output = event.delta.apply(output)
                if output.tool_name != "submit_answer":
                    output = None
                    continue
                text = self.structured_text(output)
            elif isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                text = event.part.content
            elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                text = event.delta.content_delta
            else:
                continue
            chunk = text[: 5000 - self.length]
            if chunk:
                self.emit({"delta": chunk})
                self.length += len(chunk)


def activity_hook(calls, emit, *, summaries=False):
    started = monotonic()

    async def record(ctx, *, request_context, response):
        usage = response.usage
        measured = not usage.unmeasured_requests and bool(usage.input_tokens)
        call = {
            "step": len(calls) + 1,
            "elapsed_ms": round((monotonic() - started) * 1000),
            "model": response.model_name,
            "input": usage.input_tokens if measured else None,
            "output": usage.output_tokens if measured else None,
            "cached": usage.cache_read_tokens if measured else None,
            "reasoning": usage.output_reasoning_tokens if measured else None,
        }
        if summaries:
            summary = (response.provider_details or {}).get("public_reasoning_summary")
            if isinstance(summary, str) and summary.strip():
                call["summary"] = summary.strip()[:1600]
        calls.append(call)
        if emit:
            emit({"call": call})
        return response

    return Hooks(after_model_request=record)

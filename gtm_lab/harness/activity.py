"""Per-request usage and optional provider-authored, displayable summaries."""

from time import monotonic

from pydantic_ai.capabilities import Hooks

OPENROUTER_SPENDING = (
    "This request exceeds the OpenRouter key’s remaining spending limit. "
    "Check the key’s budget or switch to Offline."
)


def openrouter_key_limit(error, route):
    if route != "openrouter":
        return False
    code = "openrouter_key_limit"
    if getattr(error, "provider_error_code", None) == code:
        return True
    body = getattr(error, "body", None)
    if not isinstance(body, dict):
        return False
    details = body.get("error", body)
    if not isinstance(details, dict):
        return False
    metadata = details.get("metadata")
    return details.get("code") == code or (
        isinstance(metadata, dict) and metadata.get("limit_source") == code
    )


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

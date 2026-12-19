"""Model identities shared by chat, CLI and shopper trials."""

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

MODEL_ID = "gpt-6.1-terra"
MODEL_LABEL = "GPT-6.1 Terra"
ROUTER_ID = f"openai/{MODEL_ID}"


def offline(route):
    def choose(messages, info):
        name = route()
        return ModelResponse(parts=[ToolCallPart(name, {}) if name else TextPart("Done")])

    return FunctionModel(choose, model_name="offline-policy-v1")


def live(route, *, key=None):
    import os

    from openai import AsyncOpenAI

    if route == "openai":
        from pydantic_ai.providers.openai import OpenAIProvider

        from .responses import AnalystResponsesModel

        client = AsyncOpenAI(
            api_key=key if key is not None else os.environ["OPENAI_API_KEY"],
            base_url="https://api.openai.com/v1",
            max_retries=0,
            timeout=25,
        )
        return AnalystResponsesModel(
            MODEL_ID,
            provider=OpenAIProvider(openai_client=client),
            settings={
                "openai_store": False,
                "openai_reasoning_effort": "low",
                "openai_reasoning_summary": "auto",
            },
        )
    if route == "openrouter":
        from pydantic_ai.models.openrouter import OpenRouterModel
        from pydantic_ai.providers.openrouter import OpenRouterProvider

        client = AsyncOpenAI(
            api_key=key if key is not None else os.environ["OPENROUTER_API_KEY"],
            base_url="https://openrouter.ai/api/v1",
            max_retries=0,
            timeout=25,
        )
        return OpenRouterModel(
            ROUTER_ID,
            provider=OpenRouterProvider(openai_client=client),
            settings={
                "openrouter_provider": {
                    "only": ["openai"],
                    "allow_fallbacks": False,
                    # OpenAI's route does not advertise parallel_tool_calls.
                    # Keep requesting sequential calls without filtering out that
                    # endpoint. The harness enforces sequencing and tool limits.
                    "require_parameters": False,
                }
            },
        )
    raise ValueError("Unknown model route")

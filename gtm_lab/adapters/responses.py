"""Whitelist the display summaries returned by the direct OpenAI Responses API."""

from pydantic_ai.models.openai import OpenAIResponsesModel


class AnalystResponsesModel(OpenAIResponsesModel):
    def _process_provider_details(self, response):
        details = super()._process_provider_details(response) or {}
        summaries = [
            part.text.strip()
            for item in response.output
            if item.type == "reasoning"
            for part in item.summary or ()
            if part.type == "summary_text" and part.text.strip()
        ]
        if summaries:
            details["public_reasoning_summary"] = "\n\n".join(summaries)[:1600]
        return details

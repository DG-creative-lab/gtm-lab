"""Operator review of one consumer platform answer."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from agent_workspace.contracts import Value


class Review(Value):
    label: Literal[
        "verified", "incompatible", "excluded", "clarified", "mentioned", "absent", "unknown"
    ]
    note: str = Field(min_length=1, max_length=1000)
    source: HttpUrl | None = None

    @model_validator(mode="after")
    def support(self):
        if self.label in ("verified", "incompatible", "excluded") and not self.source:
            raise ValueError("A product source is required for a fit judgement")
        if self.source and (self.source.username or self.source.password):
            raise ValueError("Use a public URL")
        return self


class Capture(Value):
    slot: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}$")
    prompt: str = Field(min_length=1, max_length=2000)
    text: str = Field(min_length=1, max_length=32000)
    observed_at: AwareDatetime
    setup: str = Field(min_length=1, max_length=500)
    review: Review

    @model_validator(mode="after")
    def observed(self):
        if self.observed_at > datetime.now(UTC):
            raise ValueError("Future observation")
        return self

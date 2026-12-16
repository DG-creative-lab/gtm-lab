"""Shared, strict input types."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Value(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")]
Name = Annotated[str, Field(min_length=1, max_length=140)]
Text = Annotated[str, Field(min_length=1, max_length=2000)]

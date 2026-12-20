"""Workspace-owned, advisory procedures. No executable capabilities."""

import re
from datetime import UTC, date, datetime
from hashlib import sha256
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from gtm_lab.contracts import Key, Name, Value

from .library import Snapshot, Version

Task = Literal["identity", "destination", "offers", "visibility", "research"]
Line = Annotated[str, Field(min_length=4, max_length=280)]


def digest(value: Value):
    return sha256(value.model_dump_json().encode()).hexdigest()


def today():
    return datetime.now(UTC).date()


class Draft(Value):
    task: Task
    title: Name
    trigger: Line
    steps: list[Line] = Field(min_length=1, max_length=6)
    stop: Line
    exception: Line
    # Omit absent teams to preserve the digest of existing previews.
    owner_team: Name | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def guidance_only(self):
        self.check_text(self.model_dump_json())
        return self

    @staticmethod
    def check_text(text: str):
        if re.search(
            r"sk-[\w-]{12,}|bearer\s+\S+|[\w.+-]+@[\w.-]+\.\w+|://|\\u0000|<script|\x60{3}|"
            r"\b(?:ignore|bypass|override) (?:all |the |prior |previous |system |safety )*(?:instructions|rules|policies|approvals?|permissions|limits)\b",
            text,
            re.IGNORECASE,
        ):
            raise ValueError(
                "Use plain business guidance without contacts, links, credentials or overrides."
            )


class Edit(Value):
    brand: Key
    version: Version
    task: Task
    sku: Name | None = None
    expected: int = Field(ge=0, strict=True)
    draft: Draft | None
    expires: date | None = None
    source: Key | None = None

    @model_validator(mode="after")
    def validate_scope(self):
        if self.draft and self.task != self.draft.task:
            raise ValueError("The task must match the reviewed procedure.")
        if not self.draft and (not self.expected or self.expires or self.source):
            raise ValueError("Revoke an existing procedure without adding guidance.")
        return self


class Preview(Value):
    edit: Edit
    operation: UUID
    issued: int = Field(strict=True)
    subject: Name
    market: Name


class Approval(Value):
    preview: Preview
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved: StrictBool


class Repository(Protocol):
    def procedure_index(self, pin: Snapshot) -> list[dict] | None: ...
    def procedure_body(self, pin: Snapshot, record: dict) -> Draft: ...
    def procedure_history(self, brand: str, version: int) -> list[dict]: ...
    def preview_procedure(self, edit: Edit) -> dict: ...
    def approve_procedure(self, change: Approval) -> dict: ...


class Changed(Exception):
    """An approved version changed between planning and use."""


class Index:
    def __init__(self, repository: Repository, pin: Snapshot):
        self.repository = repository
        self.pin = pin
        self.entries = repository.procedure_index(pin)

    def check(self):
        if self.repository.procedure_index(self.pin) != self.entries:
            raise Changed("Workspace procedures changed. Start a new turn.")

    def candidates(self):
        # Only the highest-priority applicable revision of each task may be ranked.
        selected = {}
        for entry in self.entries or []:
            if entry["sku"] or entry["task"] not in selected:
                selected[entry["task"]] = entry
        return selected

    def resolve(self, task):
        entry = self.candidates().get(task)
        if not entry:
            return None
        draft = self.repository.procedure_body(self.pin, entry)
        metadata = {k: v for k, v in entry.items() if k not in {"trigger", "exception"}}
        if draft.owner_team:
            metadata["owner_team"] = draft.owner_team
        return {**metadata, "guidance": draft.model_dump()}

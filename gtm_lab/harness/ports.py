"""Contracts for the loop, scoped storage and installed plugins."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import Field

from gtm_lab.contracts import Key, Value

from .skills import InstalledSkill


class EvidenceQuestion(Value):
    slot: Key
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


class Question(Value):
    text: str = Field(min_length=1, max_length=800)
    case: str = Field(default="", max_length=48)
    procedure_digest: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$", exclude_if=lambda value: value is None
    )
    view: Literal["lead", "analyst"] = "lead"
    evidence: EvidenceQuestion | None = Field(default=None, exclude_if=lambda value: value is None)


@dataclass(frozen=True)
class Capability:
    name: str
    description: str
    call: Callable[[], dict]
    skill: str | None = None


class Plugin(Protocol):
    version: str
    instructions: str
    skills: tuple[InstalledSkill, ...]

    def context(self, question: Question) -> dict: ...
    def tools(self, question: Question, reviewed: list[dict]) -> list[Capability]: ...
    def route(
        self, question: Question, observations: list[dict], previous: dict | None
    ) -> str | None: ...


class Store(Protocol):
    def start(
        self,
        key: str,
        request: dict,
        *,
        evidence_digest: str | None = None,
        confirm_new_paid: bool = False,
    ) -> dict | None: ...
    def reserve_selection_read(self, key: str, limit: int) -> None: ...
    def finish(self, key: str, result: dict) -> None: ...
    def captures(self) -> list[dict]: ...
    def history(self, *, before: str | None = None) -> list[dict]: ...

"""Per-run research capabilities. Adapters retain credentials outside the agent."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass


class SearchFailure(Exception):
    """A provider failure whose message is safe to show the operator."""


@dataclass(frozen=True)
class ResearchPorts:
    search: Callable[[str], Awaitable[dict]]
    assess: Callable[[str, dict, dict], Awaitable[dict]]
    fetch: Callable[[str], str]

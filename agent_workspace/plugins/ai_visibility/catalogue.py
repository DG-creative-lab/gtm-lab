"""Read only the installed manifest and its bundled analyst guidance."""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import Field, model_validator

from agent_workspace.contracts import Name, Text, Value
from agent_workspace.harness.skills import Skill, index_skills

from .tools.registry import HANDLERS

Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]


class ToolSpec(Value):
    id: Identifier
    label: Name
    description: Text
    skill: Identifier


class Manifest(Value):
    id: Literal["ai_visibility"]
    version: int = Field(gt=0, strict=True)
    name: Name
    description: Text
    skills: tuple[Skill, ...] = Field(min_length=1)
    tools: tuple[ToolSpec, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids(self):
        for entries in [self.skills, self.tools]:
            if len({e.id for e in entries}) != len(entries):
                raise ValueError("Repeated plugin entry")
        if {t.skill for t in self.tools} - {s.id for s in self.skills}:
            raise ValueError("Unknown tool skill")
        return self


def load(root: Path):
    manifest = Manifest.model_validate(
        yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8"))
    )
    if {tool.id for tool in manifest.tools} != HANDLERS.keys():
        raise ValueError("The installed visibility tools differ from the manifest")
    skills = root / "skills"
    installed = index_skills(skills, manifest.skills)
    base = (skills / "analyst.md").read_text(encoding="utf-8").strip()
    if not base:
        raise ValueError("Missing analyst instructions")
    return manifest, base, installed


MANIFEST, INSTRUCTIONS, SKILLS = load(Path(__file__).parent)

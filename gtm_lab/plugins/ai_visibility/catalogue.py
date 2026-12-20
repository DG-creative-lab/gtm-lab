"""Read only the installed manifest and its bundled analyst guidance."""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import Field, model_validator

from gtm_lab.contracts import Name, Text, Value
from gtm_lab.harness.skills import Registration, Skill, index_skills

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
    config = yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8"))
    entries = tuple(Registration.model_validate(item) for item in config["skills"])
    installed = index_skills(root / "skills", entries)
    manifest = Manifest.model_validate({**config, "skills": tuple(s.spec for s in installed)})
    bindings = {(t.skill, t.id) for t in manifest.tools}
    if any((s.spec.id, key) not in bindings for s in installed for key, _ in s.references):
        raise ValueError("Reference must name a tool bound to this skill")
    if {tool.id for tool in manifest.tools} != HANDLERS.keys():
        raise ValueError("The installed visibility tools differ from the manifest")
    skills = root / "skills"
    base = (skills / "analyst.md").read_text(encoding="utf-8").strip()
    if not base:
        raise ValueError("Missing analyst instructions")
    return manifest, base, installed


MANIFEST, INSTRUCTIONS, SKILLS = load(Path(__file__).parent)


# General campaigns receive only capabilities that can work without the recorded
# catalogue. New specialist tools must opt into this set after cross-client tests.
SHARED_TOOLS = frozenset(
    {
        "orchestrate_campaign",
        "generate_queries",
        "compare_recommendations",
        "assess_replication",
        "inspect_responses",
        "resolve_research_scope",
        "discover_sources",
        "verify_coverage",
        "plan_campaign",
        "read_brief",
        "inspect_coverage",
        "check_sources",
        "compare_offers",
        "test_copy",
        "next_capture",
        "plan_retest",
    }
)
if not SHARED_TOOLS <= HANDLERS.keys():
    raise ValueError("Unknown shared capability")
_shared = tuple(t for t in MANIFEST.tools if t.id in SHARED_TOOLS)
_skill_ids = {t.skill for t in _shared} | {"presentation", "audience_research"}
SHARED_SKILLS = tuple(s for s in SKILLS if s.spec.id in _skill_ids)
SHARED_MANIFEST = MANIFEST.model_copy(
    update={"tools": _shared, "skills": tuple(s.spec for s in SHARED_SKILLS)}
)
PILOT_INSTRUCTIONS = (
    (Path(__file__).parent / "pilots/skills/analyst.md").read_text(encoding="utf-8").strip()
)

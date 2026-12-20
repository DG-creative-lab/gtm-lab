"""Installed guidance is shared. Each turn discovers and resolves its own skills."""

import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import yaml
from pydantic import Field
from pydantic_ai import RunContext
from pydantic_ai.capabilities import Capability as DeferredCapability

from gtm_lab.contracts import Name, Value


class Registration(Value):
    id: str = Field(pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$", max_length=64)
    label: Name

    @property
    def folder(self):
        return self.id.replace("_", "-")


class Skill(Registration):
    description: str = Field(min_length=1, max_length=180)


def _text(root: Path, relative: Path) -> str:
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("Linked skill files are not allowed")
    if root.is_symlink() or not path.is_file():
        raise ValueError(f"Missing skill file {relative}")
    with path.open(encoding="utf-8") as stream:
        raw = stream.read(12001)
    if len(raw) > 12000 or not raw.strip():
        raise ValueError(f"Invalid skill file size {relative}")
    return raw.strip()


def _procedure(root, registration):
    raw = _text(root, Path(registration.folder) / "SKILL.md")
    header, sep, body = raw.removeprefix("---\n").partition("\n---\n")
    if not raw.startswith("---\n") or not sep or not body.strip():
        raise ValueError("Expected skill frontmatter and instructions")
    try:
        info = yaml.safe_load(header)
    except yaml.YAMLError as exc:
        raise ValueError("Invalid skill frontmatter") from exc
    if not isinstance(info, dict) or info.get("name") != registration.folder:
        raise ValueError("Skill name must match the registered folder")
    spec = Skill(id=registration.id, label=registration.label, description=info.get("description"))
    if isinstance(registration, Skill) and registration != spec:
        raise ValueError("Installed skill metadata changed")
    return spec, body.strip()


def _digest(text):
    return sha256(text.encode()).hexdigest()


@dataclass(frozen=True)
class InstalledSkill:
    spec: Skill
    root: Path
    digest: str
    references: tuple[tuple[str, str], ...] = ()

    def read(self) -> str:
        _, body = _procedure(self.root, self.spec)
        if _digest(body) != self.digest:
            raise ValueError("Skill changed since startup. Restart to use the new revision.")
        return body

    def reference(self, tool):
        expected = dict(self.references).get(tool)
        if expected is None:
            return None
        body = _text(
            self.root, Path(self.spec.folder) / "references" / (tool.replace("_", "-") + ".md")
        )
        if _digest(body) != expected:
            raise ValueError("Reference changed since startup. Restart to use the new revision.")
        return body


def index_skills(root: Path, specs: tuple[Registration, ...]) -> tuple[InstalledSkill, ...]:
    """Index trusted local packages. The model never chooses a file path."""
    if root.is_symlink() or len({s.id for s in specs}) != len(specs):
        raise ValueError("Invalid skill directory or duplicate skill ID")
    installed = []
    for entry in specs:
        spec, body = _procedure(root, entry)
        references = []
        folder = Path(spec.folder) / "references"
        for link in sorted(set(re.findall(r"\]\((references/[^)]*)\)", body))):
            if not re.fullmatch(r"references/[a-z][a-z0-9]*(?:-[a-z0-9]+)*\.md", link):
                raise ValueError("Invalid skill reference")
            key = Path(link).stem.replace("-", "_")
            references.append((key, _digest(_text(root, folder / Path(link).name))))
        installed.append(InstalledSkill(spec, root, _digest(body), tuple(references)))
    return tuple(installed)


def revision(version: str, skills: tuple[InstalledSkill, ...]) -> str:
    if not skills:
        return version
    digest = sha256()
    for skill in skills:
        digest.update(skill.spec.model_dump_json().encode())
        digest.update(skill.digest.encode())
        for key, stamp in skill.references:
            digest.update(key.encode())
            digest.update(stamp.encode())
    return f"{version}/skills-{digest.hexdigest()}"


class TurnSkills:
    """Expose procedures through Pydantic AI's native loader, with no executable grants."""

    def __init__(self, installed: tuple[InstalledSkill, ...], emit):
        self.emit = emit
        self.loads: list[dict] = []
        self._causes: dict[str, str] = {}
        self._loaded: dict[str, str] = {}
        self._catalogue = {s.spec.id: s for s in installed}
        self._references = {}
        self.reference_loads = []
        self.capabilities = [self._deferred(skill) for skill in installed]

    def after_tool(self, ctx: RunContext, tool: str, skill: str | None):
        if skill and ctx.load_capability(skill):
            self._causes[skill] = tool
        if skill and (skill, tool) not in self._references:
            reference = self._catalogue[skill].reference(tool)
            if reference:
                self._references[skill, tool] = reference
                self.reference_loads.append({"skill": skill, "tool": tool})

    def reference_instructions(self) -> str:
        return "\n\n".join(self._references.values())

    def _deferred(self, skill: InstalledSkill):
        spec = skill.spec

        async def instructions() -> str:
            if spec.id not in self._loaded:
                self._loaded[spec.id] = skill.read()
                event = {"id": spec.id, "label": spec.label, "tool": self._causes.get(spec.id)}
                self.loads.append(event)
                if self.emit:
                    self.emit({"skill": event})
            return self._loaded[spec.id]

        return DeferredCapability(
            id=spec.id, description=spec.description, defer_loading=True, instructions=instructions
        )

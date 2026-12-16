"""Installed guidance is shared. Each turn discovers and resolves its own skills."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from pydantic import Field
from pydantic_ai import RunContext
from pydantic_ai.capabilities import Capability as DeferredCapability

from agent_workspace.contracts import Name, Value


class Skill(Value):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    label: Name
    description: str = Field(min_length=1, max_length=180)


def _body(root: Path, spec: Skill) -> str:
    # Resolve only trusted installation paths. A model never provides a filename.
    folder = root / spec.id
    path = folder / "SKILL.md"
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or linked skill {spec.id}")
    with path.open(encoding="utf-8") as source:
        body = source.read(12001)
    if len(body) > 12000 or not body.strip():
        raise ValueError(f"Invalid skill size for {spec.id}")
    return body.strip()


@dataclass(frozen=True)
class InstalledSkill:
    spec: Skill
    root: Path
    digest: str

    def read(self) -> str:
        body = _body(self.root, self.spec)
        if sha256(body.encode()).hexdigest() != self.digest:
            raise ValueError("Skill changed since startup. Restart to use the new revision.")
        return body


def index_skills(root: Path, specs: tuple[Skill, ...]) -> tuple[InstalledSkill, ...]:
    """Validate and fingerprint files on startup, retaining no instruction text."""
    if root.is_symlink() or len({s.id for s in specs}) != len(specs):
        raise ValueError("Invalid skill directory or duplicate skill ID")
    return tuple(
        InstalledSkill(s, root, sha256(_body(root, s).encode()).hexdigest()) for s in specs
    )


def revision(version: str, skills: tuple[InstalledSkill, ...]) -> str:
    if not skills:
        return version
    digest = sha256()
    for skill in skills:
        digest.update(skill.spec.model_dump_json().encode())
        digest.update(skill.digest.encode())
    return f"{version}/skills-{digest.hexdigest()}"


class TurnSkills:
    """Expose procedures through Pydantic AI's native loader, with no executable grants."""

    def __init__(self, installed: tuple[InstalledSkill, ...], emit):
        self.emit = emit
        self.loads: list[dict] = []
        self._causes: dict[str, str] = {}
        self._loaded: dict[str, str] = {}
        self.capabilities = [self._deferred(skill) for skill in installed]

    def after_tool(self, ctx: RunContext, tool: str, skill: str | None):
        if skill and ctx.load_capability(skill):
            self._causes[skill] = tool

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

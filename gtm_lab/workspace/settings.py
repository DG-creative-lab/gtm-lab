"""Local workspace defaults and database compatibility."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProjectSeed:
    id: str
    name: str
    template: str


DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = (
    json.loads((DATA / "workspace.json").read_text()) if (DATA / "workspace.json").is_file() else {}
)
SEED = ProjectSeed(
    **CONFIG.get("seed", {"id": "home", "name": "First project", "template": "brief"})
)
EXAMPLES = CONFIG.get("examples", {})
TEMPLATES = {key: item["title"] for key, item in EXAMPLES.items()}


def default_database():
    if CONFIG.get("legacy_database"):
        legacy = Path(".local") / CONFIG["legacy_database"]
        if legacy.is_file():
            return legacy
    return Path(".local/workspace.sqlite")

"""Resolve and persist data for a single project."""

from hashlib import sha256

from agent_workspace.workspace.settings import DATA, EXAMPLES

from .brief import Campaign, from_brief


def initial_snapshot(project):
    """Resolve only installed examples. Never construct paths from request data."""
    key = project["template"]
    if key == "brief":
        return from_brief(project["name"], project.get("brief", "")), None
    item = EXAMPLES[key]
    raw = (DATA / "examples" / item["file"]).read_bytes()
    previous = (
        item.get("previous_revision") if sha256(raw).hexdigest() == item.get("digest") else None
    )
    return Campaign.model_validate_json(raw), previous


def load_snapshot(view):
    """Snapshot legacy records on first use and always read the persisted winner."""
    saved = view.snapshot()
    if saved is None:
        cfg, prev = initial_snapshot(view.project_record())
        saved = view.snapshot(cfg.model_dump_json(), prev)
    raw, previous = saved
    return Campaign.model_validate_json(raw), previous

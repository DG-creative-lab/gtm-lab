"""Project creation and chat requests. Project IDs are assigned by the store."""

from pydantic import Field

from gtm_lab.campaigns.brief import Campaign, from_brief
from gtm_lab.campaigns.snapshots import initial_snapshot
from gtm_lab.contracts import Value
from gtm_lab.knowledge_base.references import Document

from .settings import TEMPLATES


class NewProject(Value):
    name: str = Field(min_length=1, max_length=80)
    brief: str = Field(default="", max_length=1200)
    campaign: Campaign | None = None
    documents: list[Document] = Field(default_factory=list, max_length=1)
    template: str = Field(default="brief", min_length=1, max_length=64)


class NewChat(Value):
    title: str = Field(min_length=1, max_length=80)


class Toggle(Value):
    active: bool


def create_project(store, spec: NewProject, *, selected=None):
    if spec.template != "brief" and spec.template not in TEMPLATES:
        raise ValueError("Unknown campaign example")
    if spec.template != "brief" and (spec.brief or spec.campaign or spec.documents):
        raise ValueError("Choose one source for the campaign")
    if spec.campaign and (spec.brief or spec.documents):
        raise ValueError("Use the imported campaign or enter the brief")
    previous = None
    if spec.campaign:
        cfg = spec.campaign
    elif spec.template == "brief":
        cfg = from_brief(spec.name, spec.brief, spec.documents)
    else:
        cfg, previous = initial_snapshot(spec.model_dump())
    return store.create_project(spec, cfg.model_dump_json(), previous, selected=selected)


def project_context(store, view, spec, thread):
    """Show project names in the sidebar and only the selected conversation in the feed."""
    return {
        "projects": [{"id": item["id"], "name": item["name"]} for item in store.projects()],
        "project": spec,
        "default_project": store.default_project,
        "templates": TEMPLATES,
        "chats": view.chats(),
        "history": view.history(-1)
        if thread
        else (store.history() if spec["id"] == store.default_project else []),
    }

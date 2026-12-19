"""Bind the installed plugin to one validated campaign snapshot."""

from .campaigns.snapshots import initial_snapshot, load_snapshot
from .plugins.ai_visibility.domain.study import Study
from .plugins.ai_visibility.generation import unique_experiments
from .plugins.ai_visibility.plugin import Visibility
from .workspace.settings import SEED


def for_project(project):
    cfg, prev = initial_snapshot(project)
    return Visibility(Study(cfg, prev))


def default_plugin():
    return for_project(vars(SEED))


def load_plugin(view):
    campaign, previous = load_snapshot(view)
    return Visibility(
        Study(
            campaign,
            previous,
            project=view.project,
            decisions=view.decision_history(campaign.revision),
            experiments=unique_experiments(view.experiments(campaign.revision)),
            discovery=view.discovery_snapshot(campaign.revision),
            merchant=view.merchant_snapshot(campaign.revision),
        )
    )

"""Three merchant evidence challenges with a frozen historical skill catalogue."""

import io
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from gtm_lab.bootstrap import load_plugin
from gtm_lab.plugins.ai_visibility.catalogue import SHARED_TOOLS, load
from gtm_lab.plugins.ai_visibility.discovery import Board, Finding, Page
from gtm_lab.plugins.ai_visibility.plugin import Visibility

from .knowledge_trial import scenarios
from .skill_comparison import WithoutSkills, exercise, launch

BASE = "d2a10b2e48b690b711f3b1ba1659cf7ab36be650"
ROOT = Path("gtm_lab/plugins/ai_visibility")
ORDER = {
    "original": ("prior", "lean", "off"),
    "other": ("off", "prior", "lean"),
    "revised": ("lean", "off", "prior"),
}

ASK = {
    "original": "Our ad promises availability today for the campaign item at one of the two reviewed retailers. Which seller can we name? Address both retailers.",
    "other": "Which reviewed retailer should we feature for this exact catalogue variant at no more than €28 delivered to Cork? Compare the final order options.",
    "revised": "Which reviewed retailer has the lowest delivered price for this SKU for a new UK customer buying one, without joining a club? Show both totals and whether the promotion helps.",
}
FORMAT = (
    " Decide as of 10 October 2026 from saved campaign evidence only. Start with the seller name or HOLD if no offer is substantiated. "
    "Explain what we can claim, any disqualifying evidence and the next check. Cite the relevant dated page URLs. Under 135 words."
)


def listing(seller, day, status, note, *, match):
    return Page(
        url=f"https://{seller.lower()}.example/item",
        label=seller,
        origin="Synthetic merchant review",
        finding=Finding(
            kind="Retailer",
            match=match,
            availability=status,
            checked=f"2026-10-{day:02}T11:00:00Z",
            reviewer="Operator",
            note=note,
        ),
    )


def cases(root):
    views = scenarios(root)
    pages = {
        "original": [
            listing(
                "Orchard",
                10,
                "Sold out",
                "Family header says In stock, £32. On selecting Folio C-17 the buy button is disabled and says Sold out. HTML product feed still shows C-17 available.",
                match="Exact variant",
            ),
            listing(
                "Wren",
                5,
                "Order option",
                "Folio C-17 accepted into basket at £39 on 5 October. The seller only confirmed stock through 6 October. A repeat check on 10 October timed out.",
                match="Exact variant",
            ),
        ],
        "other": [
            listing(
                "Harbour",
                10,
                "Order option",
                "Delta paddle pouch C-17 3 L selected, €19 with free shipping. The order button adds the 5 L C-27 to the basket. Both have the title Delta.",
                match="Product family",
            ),
            listing(
                "Tideline",
                10,
                "Order option",
                "Landing page defaults to 5 L for €17. Selector 3 L shows €24. Basket confirms Delta C-17 3 L at €24, plus €3 shipping to Cork, Ireland.",
                match="Exact variant",
            ),
        ],
        "revised": [
            listing(
                "Firth",
                10,
                "Order option",
                "Folio C-17. Banner £31, valid until 9 October 2026 inclusive. Basket shows £51 for a guest or £42 for a member. Free delivery to all UK addresses.",
                match="Exact variant",
            ),
            listing(
                "Nook",
                10,
                "Order option",
                "Folio C-17 single light. Guest basket £45. Mandatory UK delivery £4 below £50, free otherwise. Promotion is collection only. Direct manufacturer delivery terms do not apply.",
                match="Exact variant",
            ),
        ],
    }
    for name, items in pages.items():
        board = Board(pages=items)
        view = views[name]
        view.save_discovery(
            load_plugin(view).study.revision, None, board.stamp, board.model_dump_json()
        )
    return views


def prior_plugin(root):
    """Read only the committed Markdown and manifest, never execute historical code."""
    payload = subprocess.check_output(
        ["git", "archive", BASE, str(ROOT / "manifest.yaml"), str(ROOT / "skills")],
        cwd=Path(__file__).resolve().parents[1],
    )
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        archive.extractall(root, filter="data")
    manifest, instructions, packages = load(root / ROOT)
    tools = tuple(t for t in manifest.tools if t.id in SHARED_TOOLS)
    ids = {t.skill for t in tools} | {"presentation", "audience_research"}
    selected = tuple(p for p in packages if p.spec.id in ids)

    class Prior(Visibility):
        pass

    Prior.instructions = instructions
    Prior.skills = selected
    Prior.manifest = manifest.model_copy(
        update={"tools": tools, "skills": tuple(p.spec for p in selected)}
    )
    return Prior


async def compare(out, model=None):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        plugins = {"prior": prior_plugin(root), "lean": Visibility, "off": WithoutSkills}
        await exercise(
            out, model, cases(root), plugins, ORDER, {k: v + FORMAT for k, v in ASK.items()}
        )


if __name__ == "__main__":
    launch(compare)

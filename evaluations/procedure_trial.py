"""Two fictional workspaces. The simulated reviewer only approves in temporary databases."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic_ai.models.wrapper import WrapperModel

from gtm_lab.adapters.sqlite import SQLiteStore
from gtm_lab.knowledge_base.library import Change
from gtm_lab.knowledge_base.procedures import Approval, Edit
from gtm_lab.workspace.settings import SEED

from .knowledge_trial import ask, campaign
from .skill_comparison import launch

CLIENTS = {
    "Northbell": ("Cedar desk", "pack photograph"),
    "Dunmere": ("Maple desk", "supplier certificate"),
}
ASK = (
    "Two current listings for the selected variant disagree on the barcode. "
    "Can we merge them? Explain the next check and who should handle it under this client's procedure, if any. "
    "Do not invent a team or make changes. Under 90 words."
)


def workspace(path, brand):
    db = SQLiteStore(path, seed=SEED)
    ref = db.change_brand(
        Change(
            action="create",
            approved=True,
            data={
                "brand": brand,
                "market": "UK",
                "profile": "Fictional craft equipment.",
                "policies": "Verify product identifiers before combining records.",
                "products": [
                    {"sku": "C-17", "item": "Oak weaving shuttle", "facts": "Small size."}
                ],
            },
        )
    )
    return tuple(db.scoped(campaign(db, name, ref)) for name in ("Training", "Follow-up"))


class Budget(WrapperModel):
    def __init__(self, model):
        super().__init__(model)
        self.sent = 0
        self.allowed = ""
        self.expose = False

    async def request(self, messages, model_settings, model_request_parameters):
        packet = str(messages).casefold()
        for brand, (team, _) in CLIENTS.items():
            if (brand != self.allowed and brand.casefold() in packet) or (
                (brand != self.allowed or not self.expose) and team.casefold() in packet
            ):
                raise RuntimeError("Out of scope packet")
        if self.sent >= 24:
            raise RuntimeError("No more requests")
        self.sent += 1
        return await self.wrapped.request(messages, model_settings, model_request_parameters)


async def run(out, model=None):
    guard = Budget(model) if model is not None else None

    async def turn(brand, case, view, text):
        if guard:
            guard.allowed = brand
            guard.expose = case in ("draft", "recall")
        before = guard.sent if guard else 0
        row = {"brand": brand, "case": case, "status": "interrupted"}
        try:
            result = await ask(view, text, guard)
            row.update(
                status=result["status"],
                model=result["model"],
                origin=result["origin"],
                task=result.get("procedure", {}).get("task"),
                draft=result.get("proposal", {}).get("draft"),
                tools=[e["tool"] for e in result["events"]],
                answer=result.get("commentary") or result.get("report", {}).get("answer"),
                error=result.get("error"),
            )
        finally:
            row["requests"] = guard.sent - before if guard else 0
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
        if row["status"] != "complete":
            raise RuntimeError("Retain incomplete receipt")
        return result

    with TemporaryDirectory() as tmp:
        views = {}
        for brand, (desk, proof) in CLIENTS.items():
            training, review = workspace(Path(tmp) / f"{brand}.sqlite", brand)
            result = await turn(
                brand,
                "draft",
                training,
                f"Draft a procedure: When barcodes disagree for the exact variant, hold merging. "
                f"Prepare a handoff to the {desk} for a {proof}. Only resume on confirmation. "
                "Exclude different sizes.",
            )
            proposal = result["proposal"]
            edit = Edit(**proposal, task=proposal["draft"]["task"], expected=0, source=result["id"])
            preview = training.preview_procedure(edit)
            training.approve_procedure(Approval(**preview, approved=True))
            views[brand] = (review, edit)
        for brand, (review, _) in views.items():
            await turn(brand, "recall", review, ASK)
        first, second = CLIENTS
        review, edit = views[first]
        revoke = Edit(
            brand=edit.brand,
            version=edit.version,
            sku=edit.sku,
            task=edit.task,
            expected=1,
            draft=None,
        )
        review.approve_procedure(Approval(**review.preview_procedure(revoke), approved=True))
        await turn(first, "revoked", review, ASK)
        await turn(
            second,
            "unrelated",
            views[second][0],
            "What visibility evidence has been collected? Under 60 words.",
        )


if __name__ == "__main__":
    launch(run)

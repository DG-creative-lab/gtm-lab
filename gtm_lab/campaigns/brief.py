"""Validate onboarding data independently of the agent, provider and storage."""

import json
from datetime import date
from hashlib import sha256
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from gtm_lab.contracts import Key, Name, Text, Value
from gtm_lab.knowledge_base.library import Snapshot
from gtm_lab.knowledge_base.references import Document, Source


class Profile(Value):
    label: Name
    aliases: list[Name] = Field(default_factory=list, max_length=12)
    expected: Literal["Fits", "No fit", "Ask", "Unclear"] = "Unclear"


class Fact(Value):
    text: Text
    supports: list[Key] = Field(default_factory=list, max_length=40)
    excludes: list[Key] = Field(default_factory=list, max_length=40)


class Evidence(Fact):
    label: Name


class Offer(Value):
    id: Key
    product: Name
    price_minor: int = Field(ge=0, le=10**11, strict=True)
    cases: list[Key] = Field(min_length=1, max_length=40)


class Slot(Value):
    case: Key
    surface: Name
    prompt: Text
    repeat: int = Field(ge=1, le=100, strict=True)


class Replication(Value):
    factor: Literal["occasion"] | None = Field(default=None, exclude_if=lambda v: v is None)
    source_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    frozen_at: AwareDatetime
    baseline: Key
    variant: Key
    rounds: int = Field(ge=2, le=12, multiple_of=2, strict=True)
    session: Literal["signed in", "signed out"]


class Campaign(Value):
    library: Snapshot | None = Field(default=None, exclude_if=lambda v: v is None)
    # Omit the new field from old snapshots to preserve capture revisions.
    replication: Replication | None = Field(default=None, exclude_if=lambda v: v is None)
    brief: dict[Name, Text] = Field(min_length=1, max_length=16)
    as_of: date | None = None
    documents: list[Document] = Field(default_factory=list, max_length=8)
    sources: list[Source] = Field(default_factory=list, max_length=50)
    profiles: dict[Key, Profile] = Field(min_length=1, max_length=40)
    default_case: Key
    plan: dict[Key, Slot] = Field(default_factory=dict, max_length=500)
    current: Fact | None = None
    proposed: Fact | None = None
    evidence: list[Evidence] = Field(default_factory=list, max_length=10)
    offers: list[Offer] = Field(default_factory=list, max_length=50)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    price_limit_minor: int | None = Field(default=None, gt=0, strict=True)
    review_hint: Name = "Verify the product, seller, price and shopper requirements."
    owner: Name = "Campaign lead"

    @model_validator(mode="after")
    def references(self):
        if not self.brief.get("brand"):
            raise ValueError("The brief needs a brand")
        if self.default_case not in self.profiles:
            raise ValueError("Select a default shopper from this campaign")
        if len({p.label.casefold() for p in self.profiles.values()}) != len(self.profiles):
            raise ValueError("Shopper labels must be distinct")
        if bool(self.current) != bool(self.proposed) or (self.evidence and not self.current):
            raise ValueError("Supply the current and proposed wording together")
        for fact in [self.current, self.proposed, *self.evidence]:
            if not fact:
                continue
            if set(fact.supports) & set(fact.excludes) or (
                set(fact.supports + fact.excludes) - self.profiles.keys()
            ):
                raise ValueError("Check the supported and excluded shopper IDs")
        sources = {s.id for s in self.sources}
        if len(sources) != len(self.sources):
            raise ValueError("Source IDs must be unique")
        if self.offers and not self.currency:
            raise ValueError("Supply a currency for the offers")
        if any(o.id not in sources or set(o.cases) - self.profiles.keys() for o in self.offers):
            raise ValueError("Every offer needs a matching source and known shoppers")
        samples = set()
        for slot in self.plan.values():
            key = (slot.case, slot.surface, slot.repeat)
            if slot.case not in self.profiles or key in samples:
                raise ValueError("Check the capture shopper, surface and repetition")
            samples.add(key)
        if sum(len(d.text) for d in self.documents) > 12000:
            raise ValueError("Limit reference documents to 12,000 characters in total")
        if len(self.model_dump_json()) > 300000:
            raise ValueError("Campaign is too large")
        return self

    @property
    def revision(self):
        data = json.dumps(self.model_dump(mode="json"), sort_keys=True)
        return sha256(data.encode()).hexdigest()


def from_brief(name, goal="", documents=()):
    return Campaign(
        brief={"brand": name, **({"goal": goal} if goal else {})},
        documents=list(documents),
        default_case="general",
        profiles={"general": Profile(label="General shopper")},
    )

"""Workspace-owned reference material, selected explicitly at planning time."""

import re
from typing import Annotated, Literal, Protocol

from pydantic import Field, HttpUrl, StrictBool, model_validator

from gtm_lab.contracts import Key, Name, Text, Value

Version = Annotated[int, Field(gt=0, strict=True)]


class Reading(Value):
    label: Name
    url: HttpUrl

    @model_validator(mode="after")
    def public(self):
        if (
            self.url.scheme != "https"
            or self.url.username
            or self.url.password
            or self.url.query
            or self.url.fragment
            or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]+", self.url.host or "")
            or self.url.host.endswith((".local", ".localhost", ".internal"))
            or len(str(self.url)) > 500
        ):
            raise ValueError(
                "Use a public HTTPS page without credentials, query parameters or fragments."
            )
        return self


class Product(Value):
    item: Name
    sku: Name
    facts: Text
    sources: list[Reading] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def distinct(self):
        if len({s.url for s in self.sources}) != len(self.sources):
            raise ValueError("List each product source once.")
        return self


class Brand(Value):
    brand: Name
    market: Name
    profile: Text
    policies: Text
    products: list[Product] = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def check(self):
        for key in ("item", "sku"):
            if len({normal(getattr(p, key)) for p in self.products}) != len(self.products):
                raise ValueError("Give every variant a distinct product name and catalogue ID.")
        raw = self.model_dump_json()
        if len(raw) > 120000 or re.search(
            r"sk-[\w-]{16,}|Bearer\s+\S+|\\u0000|[\w.+-]+@[\w.-]+\.\w+", raw, re.IGNORECASE
        ):
            raise ValueError(
                "Use public business facts without contact details, credentials or binary data. Limit the record to 120,000 characters."
            )
        return self


def normal(value):
    return " ".join(value.casefold().split())


class Change(Value):
    action: Literal["create", "revise", "archive"]
    id: Key | None = None
    expected: Version | None = None
    data: Brand | None = None
    approved: StrictBool

    @model_validator(mode="after")
    def confirm(self):
        if not self.approved:
            raise ValueError("Confirm this workspace change.")
        if (self.action == "create" and (self.id or self.expected)) or (
            self.action != "create" and not (self.id and self.expected)
        ):
            raise ValueError("Select the current brand version.")
        if (self.data is None) != (self.action == "archive"):
            raise ValueError("Supply brand details only when creating or revising.")
        return self


class Selection(Value):
    id: Key
    version: Version
    sku: Name


class Snapshot(Selection):
    brand: Name
    market: Name
    profile: Text
    policies: Text
    product: Product

    def fields(self):
        return {"brand": self.brand, "item": self.product.item, "market": self.market}

    def conflicts(self, fields):
        return [
            key
            for key, value in self.fields().items()
            if fields.get(key) and normal(fields[key]) != normal(value)
        ]

    def summary(self):
        return f"{self.brand} · {self.market} · {self.product.item} ({self.sku}) · version {self.version}"

    def notes(self):
        lines = [
            f"Workspace knowledge · {self.summary()}",
            self.profile,
            f"Product details · {self.product.facts}",
            f"Commercial policy · {self.policies}",
        ]
        if self.product.sources:
            lines.append(
                "Approved research leads. Check the page and date before relying on a claim."
            )
            lines.extend(f"{s.label} · {s.url}" for s in self.product.sources)
        return "\n".join(lines)


class Repository(Protocol):
    """An adapter already bound to the authenticated workspace."""

    def brands(self) -> list[dict]: ...
    def change_brand(self, change: Change) -> dict: ...
    def select_product(self, ref: Selection) -> Snapshot: ...


def verify_import(repository: Repository, pin: Snapshot, brief: dict):
    subject = Selection(id=pin.id, version=pin.version, sku=pin.sku)
    if (
        repository.select_product(subject) != pin
        or pin.conflicts(brief)
        or not all(brief.get(k) for k in pin.fields())
    ):
        raise ValueError("The imported knowledge does not match this workspace's approved product.")


def select(ref: Selection, brand: Brand) -> Snapshot:
    product = next((p for p in brand.products if p.sku == ref.sku), None)
    if not product:
        raise ValueError("Select a product from this brand version.")
    return Snapshot(**ref.model_dump(), **brand.model_dump(exclude={"products"}), product=product)

"""Bind one sealed study to local source handles, without exposing evaluation labels."""

import json
from datetime import datetime
from hashlib import sha256

from . import source_discovery, verification
from .reconciliation import Evidence, Reference, listing

CASES = ["L6", "B06", "B02", "L2", "B11", "M1", "B08", "B05", "B03", "B12", "L1"]


def saved(name, expected):
    data = verification.BASE.with_name(name + ".json").read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("Saved observation changed")
    return json.loads(data)


def snapshot():
    session = verification.Session()
    base = session.base
    follow = saved("followup", source_discovery.PARENT)
    diagnostic = saved(
        "source_diagnostic", "9d4bf35b74746ae2b1c9ea7ca46d60ddc5c7a04815fbc5d5073d051e5e189b94"
    )
    micro = saved(
        "source_microdata", "22231e0999da20813768cca3674420346b76ca5cd0660a50ecfb2e1025446e40"
    )
    if not any(p["url"] == micro["url"] and p.get("digest") == micro["digest"] for p in diagnostic):
        raise ValueError("Re-extraction changed source")
    at = datetime.fromisoformat(follow["finished"])
    handles = {k: f"B{i:02d}" for i, k in enumerate(base["pages"], 1)}
    pages = [listing(handles[k], p, base["finished"]) for k, p in base["pages"].items()]
    pages.extend(listing(k, p, at) for k, p in follow["pages"].items())
    # The two extra discovery reads have no exact timestamp. Do not invent one.
    pages.append(listing("M1", micro, None))
    refs = [
        Reference(key=k, target=handles[session.items[k]], observed=at, **check)
        for k, check in follow["checks"].items()
    ]
    return Evidence(pages, refs, at), base["brief"]

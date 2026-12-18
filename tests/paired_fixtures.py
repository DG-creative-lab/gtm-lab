"""Shared synthetic study inputs for the paired experiment tests."""

import json
from datetime import UTC, datetime, timedelta

from gtm_lab.bootstrap import default_plugin
from gtm_lab.campaigns.brief import Campaign
from gtm_lab.plugins.ai_visibility.discovery import Page
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.experiments import content
from gtm_lab.plugins.ai_visibility.experiments import variant_probe as probe
from gtm_lab.plugins.ai_visibility.experiments.variant_probe import URLS
from gtm_lab.plugins.ai_visibility.identity import listings
from gtm_lab.plugins.ai_visibility.merchant_pages import TORRIE
from gtm_lab.plugins.ai_visibility.replication import Request, prepare


def source():
    profiles = {"base": "Fits", "cue": "Fits", "unspecified": "Ask", "other": "No fit"}
    surfaces = ["ChatGPT Search", "Meta Muse", "Google AI Mode"]
    prompts = [
        "Original machine.",
        "Original machine. Prefer home compostable pods.",
        "Machine unknown.",
        "Vertuo machine.",
    ]
    return Study(
        Campaign.model_validate(
            {
                "brief": {
                    "brand": "Grind",
                    "market": "UK",
                    "item": "Decaf pods",
                    "dataset": "Synthetic answers for a fictional experiment.",
                },
                "profiles": {k: {"label": k, "expected": v} for k, v in profiles.items()},
                "default_case": "base",
                "plan": {
                    f"x{i}-{j}": {
                        "case": c,
                        "surface": s,
                        "repeat": 1,
                        "prompt": prompts[i] + " Which UK decaf pods would you choose?",
                    }
                    for i, c in enumerate(profiles)
                    for j, s in enumerate(surfaces)
                },
            }
        )
    )


def freeze(s, rounds=4):
    campaign = prepare(
        s, Request(revision=s.revision, approved=True, session="signed in", rounds=rounds)
    )
    frozen = campaign.replication.model_copy(update={"frozen_at": datetime(2020, 1, 1, tzinfo=UTC)})
    return Study(campaign.model_copy(update={"replication": frozen}))


def exercise():
    s = freeze(source())
    # ChatGPT gains twice, loses once, ties once. Muse always misses. Google always gains.
    patterns = {
        "ChatGPT Search": ("0011", "1101"),
        "Meta Muse": ("0000", "0000"),
        "Google AI Mode": ("0000", "1111"),
    }
    rows = []
    for i, (key, t) in enumerate(s.plan.items(), 1):
        hit = (
            t["case"] in ("base", "cue")
            and patterns[t["surface"]][t["case"] == "cue"][t["repeat"] - 1] == "1"
        )
        quote = "Grind decaf" if hit else "Example decaf"
        rows.append(
            dict(
                **t,
                slot=key,
                origin="operator",
                revision=s.revision,
                text=quote,
                conditions={"session": "signed in", "settings": "matched"},
                observed_at=(s.data.replication.frozen_at + timedelta(minutes=i)).isoformat(),
                review={"label": "unknown" if hit else "absent"},
                matches=[
                    {
                        "quote": quote,
                        "role": "Recommended",
                        "rank": 2 if hit else 1,
                        "pick": not hit,
                        "result": {
                            "state": "Family only" if hit else "Outside catalogue",
                            "candidates": [],
                        },
                    }
                ],
            )
        )
    return s, rows


def product_html():
    return (
        '<script type="application/ld+json">'
        + json.dumps(
            {
                "@type": "ProductGroup",
                "brand": {"name": "Grind"},
                "url": probe.URLS["shared"],
                "productGroupID": "6925611401273",
                "hasVariant": [
                    {
                        "@type": "Product",
                        "name": "10 Pod Box - " + blend,
                        "sku": sku,
                        "url": probe.URLS[key],
                        "offers": {"@type": "Offer", "url": probe.URLS[key]},
                    }
                    for key, (blend, sku) in probe.TARGETS.items()
                ],
            }
        )
        + "</script>"
    )


def example():
    study = default_plugin().study
    variants = [{"blend": name.capitalize(), "sku": sku} for name, sku in probe.TARGETS.values()]
    page = Page(
        url=probe.URLS["shared"],
        label="Grind",
        origin="Synthetic",
        finding={
            "kind": "Brand",
            "match": "Named blend",
            "pack": 10,
            "price": "£4.75",
            "availability": "Order option",
            "variants": variants,
            "note": "Local fixture",
            "checked": "2026-12-17",
        },
        check={
            "at": "2026-12-17",
            "status": "Signals found",
            "digest": "a" * 64,
            "offers": [
                {
                    **v,
                    "pack": 10,
                    "price": "£4.75",
                    "availability": "In stock",
                    "selector": url.split("=")[1],
                }
                for v, url in zip(variants, [probe.URLS["house"], probe.URLS["dark"]], strict=True)
            ],
        },
    )
    study.board = study.board.model_copy(update={"pages": [page]})
    lines = []
    for i, item in enumerate(listings(study.board)):
        lines.append(
            {
                "slot": str(i),
                "item": item["id"],
                "url": item["variant_url"],
                "route": "Variant link",
                "flags": [],
                "pick": bool(i),
            }
        )
    review = {
        "lines": lines,
        "ideas": [{"kind": "occasion", "title": "Test occasion", "slots": ["1"]}],
        "excluded": 0,
        "harms": [],
    }
    return study, review


def commercial_sample():
    study, rows = exercise()
    study.board = example()[0].board
    for row in rows:
        row["matches"] = []
        row["review"] = {"label": "absent"}

    def add(case, surface, repeat, arm, url, pick=True, extra=""):
        row = next(
            r for r in rows if (r["case"], r["surface"], r["repeat"]) == (case, surface, repeat)
        )
        quote = f"Grind {arm} Decaf 10 pods"
        row["text"] += "\n" + quote + extra
        row["review"] = {"label": "unknown"}
        row["matches"].append(
            {
                "quote": quote,
                "role": "Recommended",
                "link": url,
                "rank": len(row["matches"]) + 1,
                "pick": pick,
                "result": {"state": "Candidate", "candidates": []},
            }
        )
        return row["slot"]

    add("cue", "Meta Muse", 1, "Dark", URLS["dark"])
    add("cue", "Meta Muse", 1, "House", URLS["house"], False)
    add("cue", "ChatGPT Search", 2, "House", URLS["shared"])
    add("base", "Google AI Mode", 3, "House", "")
    add("cue", "Google AI Mode", 3, "House", URLS["shared"], extra="\n£64.20\nAnother merchant\n")
    control = add("unspecified", "Meta Muse", 4, "House", URLS["house"])
    return study, rows, control


def rival(row, *, pick=True, rank=1, link=TORRIE, role="Recommended", name="Torrié Decaf 10 pods"):
    row["matches"].append(
        {
            "quote": name,
            "role": role,
            "pick": pick,
            "link": link,
            "rank": rank,
            "result": {"state": "Outside catalogue", "candidates": []},
        }
    )
    if pick:
        row["text"] = (
            "I'd pick Torrié Decaf. TÜV-certified and chocolatey for after dinner.\nPrivate example marker"
        )
    row["text"] += "\n" + name


def citation_study():
    s, rows, _ = commercial_sample()
    for r in rows:
        if r["case"] == "unspecified":
            rival(r)
        if r["case"] != "cue":
            continue
        if r["surface"] == "Meta Muse" and r["repeat"] == 1:
            rival(r, rank=3, pick=False)
        if r["surface"] == "ChatGPT Search" and r["repeat"] == 1:
            rival(r, link="", name="Torrie Home Compostable Decaf")
        if r["surface"] == "ChatGPT Search" and r["repeat"] == 3:
            rival(r, pick=False)
        if r["surface"] == "Google AI Mode" and r["repeat"] == 1:
            rival(r, name="Torrié decaf pack of 20")
    return s, rows


def content_sample():
    source, rows = citation_study()
    plan = {
        k: v.model_copy(
            update={
                "prompt": v.prompt.replace(
                    "Original machine.", "Original machine for after dinner."
                )
            }
        )
        for k, v in source.data.plan.items()
    }
    s = Study(source.data.model_copy(update={"plan": plan}), project="synthetic")
    s.board = source.board
    for row in rows:
        row.update(prompt=plan[row["slot"]].prompt, revision=s.revision)
    return s, rows


def child():
    s, rows = content_sample()
    data = content.report(s, rows)["contentExperiment"]
    campaign = content.prepare(s, rows, content.Approval(approved=True, basis=data["basis"]))
    assert campaign.replication.source_revision == s.revision
    assert campaign.replication.factor == "occasion" and s.data.replication.factor is None
    assert len(campaign.plan) == 48
    for slot in campaign.plan.values():
        orig = next(t for t in s.plan.values() if t["case"] == slot.case)
        if slot.case in ("base", "cue"):
            assert "compost" in slot.prompt
            assert ("after dinner" in slot.prompt) == (slot.case == "cue")
        else:
            assert slot.prompt == orig["prompt"]
    fresh = Study(campaign, project="new")
    assert not fresh.indexed(rows)
    results = []
    for i, (key, slot) in enumerate(fresh.plan.items(), 1):
        match = []
        if slot["case"] in ("base", "cue"):
            picks = slot["case"] == "cue" and slot["surface"] == "Meta Muse"
            title = "Torrié Decaf 10 pods" if picks else "Grind House Decaf 10 pods"
            match = [
                {
                    "quote": title,
                    "role": "Recommended",
                    "pick": True,
                    "rank": 1,
                    "link": TORRIE if picks else "",
                    "result": {"state": "Candidate", "candidates": []},
                }
            ]
        results.append(
            {
                **slot,
                "slot": key,
                "text": match[0]["quote"] if match else "Other",
                "origin": "operator",
                "matches": match,
                "revision": fresh.revision,
                "review": {"label": "unknown" if match else "absent"},
                "conditions": {"session": "signed in", "settings": "matched"},
                "observed_at": (campaign.replication.frozen_at + timedelta(minutes=i)).isoformat(),
            }
        )
    return fresh, results

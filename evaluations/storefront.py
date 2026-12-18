"""Check every simulated state against Chromium and the merchant parser, offline."""

import json
import os
import subprocess

from gtm_lab.plugins.ai_visibility import merchant_pages as pages
from gtm_lab.plugins.ai_visibility.experiments import storefront as lab
from gtm_lab.plugins.ai_visibility.experiments.landing import PLAN, extract

DRIVER = lab.ROOT / "frontend/storefront.mjs"


def validate(output):
    model = lab.expected()
    for index, (case, row) in enumerate(zip(model["cases"], output["rows"], strict=True)):
        if row["index"] != index or len(row["samples"]) != 2:
            raise ValueError("Incomplete browser assignment")
        for raw in row["samples"]:
            if raw != {"product": True, "label": case["visible"], "button": case["visible"]}:
                raise ValueError(f"Unstable or unexpected selection at {index}")
        doc = pages.Document()
        doc.feed(row["html"])
        doc.close()
        (group,) = pages.nodes(doc.schemas)
        products = group["hasVariant"]
        if len(products) != 2 or ("offers" in products[1]) != case["listed"]:
            raise ValueError("Unexpected offer fixture")
        for item, (name, variant) in zip(
            products, model["product"]["variants"].items(), strict=True
        ):
            if (
                item.get("sku") != variant["sku"]
                or item.get("name") != "10 Pod Box - " + name
                or item.get("url") != pages.TASTER + "?variant=" + variant["id"]
            ):
                raise ValueError("Variant identity drift")
        buy = pages.buy_target(doc, products)
        sku = model["product"]["variants"][case["buy"]]["sku"]
        evidence = extract(case["arm"], row["html"])
        if (
            not evidence
            or evidence["offer_matches"] != case["verified"]
            or buy != f"{case['buy']} · {sku}"
        ):
            raise ValueError(f"Unexpected product evidence at {index}")
    return {"browser": output["browser"], "digest": lab.digest(model), "model": model}


def run():
    source = {
        "product": lab.product_data(),
        "context": PLAN["context"],
        "cases": list(lab.assignments()),
    }
    observed = subprocess.run(
        ["node", str(DRIVER)],
        input=json.dumps(source),
        text=True,
        capture_output=True,
        check=True,
        timeout=120,
        env={
            k: os.environ[k]
            for k in ("HOME", "PATH", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH")
            if k in os.environ
        },
    )
    return validate(json.loads(observed.stdout))


if __name__ == "__main__":
    checked = run()
    path = lab.ARTIFACT
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(checked, ensure_ascii=False, indent=2) + "\n")
    pending.replace(path)
    print(
        f"Verified {len(checked['model']['cases'])} simulated states in Chromium {checked['browser']}."
    )

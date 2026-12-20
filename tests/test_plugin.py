"""Independent checks for the shipped plugin, with no model traffic."""

import asyncio
from pathlib import Path
from shutil import copytree

import pytest
import yaml

from gtm_lab.adapters.models import offline
from gtm_lab.adapters.sqlite import Conflict, SQLiteStore
from gtm_lab.bootstrap import default_plugin
from gtm_lab.harness import Harness
from gtm_lab.harness.ports import Question
from gtm_lab.plugins.ai_visibility import catalogue
from gtm_lab.plugins.ai_visibility.planning import planning_report
from gtm_lab.workspace.settings import SEED

ROOT = Path(catalogue.__file__).parent


def test_installed_analyst():
    plugin = default_plugin()
    expected = {
        "resolve_research_scope",
        "discover_sources",
        "verify_coverage",
        "generate_queries",
        "inspect_responses",
        "compare_recommendations",
        "assess_replication",
        "analyse_shopper_occasions",
        "test_product_content",
        "optimise_variant_citations",
        "estimate_commercial_impact",
        "validate_blend_repair",
        "diagnose_storefront",
        "select_experiment",
        "reconcile_recommendations",
        "discover_candidates",
        "compare_candidate_coverage",
        "validate_simulation",
        "simulate_retrieval",
        "interpret_shopper_intent",
        "compare_discoverability",
        "inspect_commerce_protocols",
        "orchestrate_campaign",
        "review_campaign_decision",
        "simulate_interventions",
        "simulate_storefront",
        "inspect_merchant_readiness",
        "compare_competitors",
        "propose_hypotheses",
        "resolve_products",
        "plan_campaign",
        "read_brief",
        "inspect_coverage",
        "check_sources",
        "compare_offers",
        "test_copy",
        "next_capture",
        "plan_retest",
    }
    capabilities = plugin.tools(Question(text="Inspect coverage"), [])
    assert {t.name for t in capabilities} == expected
    assert [(t.name, t.description) for t in capabilities] == [
        (t.id, t.description) for t in plugin.manifest.tools
    ]
    skills = {s.id for s in plugin.manifest.skills}
    assert skills == {
        "research_scope",
        "digital_coverage",
        "shopper_queries",
        "response_attribution",
        "recommendation_intelligence",
        "replication_analysis",
        "shopper_occasions",
        "content_experiments",
        "variant_citations",
        "commercial_impact",
        "blend_regression",
        "storefront_diagnosis",
        "hypothesis_validation",
        "catalogue_reassessment",
        "candidate_discovery",
        "retrieval_coverage",
        "simulation_validation",
        "retrieval_simulation",
        "shopper_intent",
        "catalogue_discoverability",
        "commerce_protocols",
        "storefront_simulation",
        "merchant_readiness",
        "competitor_intelligence",
        "hypothesis_design",
        "product_identity",
        "campaign_planning",
        "campaign_brief",
        "audience_research",
        "product_discovery",
        "representation_analysis",
        "shopper_simulation",
        "competitive_analysis",
        "campaign_orchestration",
        "campaign_decisions",
        "intervention_design",
        "visibility_measurement",
        "presentation",
    }
    for skill in skills:
        body = (
            (ROOT / "skills" / skill.replace("_", "-") / "SKILL.md")
            .read_text()
            .split("---\n", 2)[2]
            .strip()
        )
        assert body not in plugin.instructions
        assert next(s for s in plugin.skills if s.spec.id == skill).read() == body
    assert "Reference marker" not in plugin.instructions


@pytest.mark.parametrize(
    "mutation",
    [
        "omit",
        "inject",
        "replace",
        "duplicate",
        "path",
        "missing",
        "empty",
        "unknown_skill",
        "missing_description",
        "wrong_reference_tool",
        "wrong_package_name",
        "linked",
    ],
)
def test_broken_installation_fails_at_load(tmp_path, mutation):
    copytree(ROOT / "skills", tmp_path / "skills")
    data = yaml.safe_load((ROOT / "manifest.yaml").read_text())
    if mutation == "omit":
        data["tools"].pop()
    elif mutation == "inject":
        data["tools"].append(dict(data["tools"][0], id="publish"))
    elif mutation == "replace":
        data["tools"][0]["id"] = "publish"
    elif mutation == "duplicate":
        data["skills"].append(data["skills"][0])
    elif mutation == "path":
        data["skills"][0]["id"] = "../outside"
    elif mutation == "missing":
        data["skills"][0]["id"] = "unknown"
    elif mutation == "unknown_skill":
        data["tools"][0]["skill"] = "unknown"
    elif mutation == "wrong_reference_tool":
        folder = tmp_path / "skills" / "digital-coverage"
        path = folder / "SKILL.md"
        path.write_text(path.read_text().replace("verify-coverage.md", "read-brief.md"))
        (folder / "references" / "read-brief.md").write_text("Unexpected guidance")
    elif mutation == "wrong_package_name":
        path = tmp_path / "skills" / "presentation" / "SKILL.md"
        path.write_text(path.read_text().replace("name: presentation", "name: unexpected"))
    elif mutation == "missing_description":
        path = tmp_path / "skills" / "presentation" / "SKILL.md"
        path.write_text(path.read_text().replace("description:", "removed:"))
    elif mutation == "linked":
        path = tmp_path / "skills" / "presentation" / "SKILL.md"
        path.rename(tmp_path / "untrusted")
        path.symlink_to(tmp_path / "untrusted")
    elif mutation == "empty":
        (tmp_path / "skills" / "presentation" / "SKILL.md").write_text(" ")
    (tmp_path / "manifest.yaml").write_text(yaml.safe_dump(data))
    with pytest.raises((ValueError, FileNotFoundError)):
        catalogue.load(tmp_path)


def test_skill_revision_cannot_replay_or_reuse_stale_context(tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path / "test.sqlite", seed=SEED)
    original = default_plugin()
    first = Harness(original, store, offline)
    q = Question(text="Compare offers")
    assert asyncio.run(first.ask("one", q))["status"] == "complete"
    monkeypatch.setattr(
        type(original), "instructions", original.instructions + "\nUpdated guidance"
    )
    new = default_plugin()
    assert original.version != new.version and original.study.revision == new.study.revision
    second = Harness(new, store, offline)
    with pytest.raises(Conflict):
        asyncio.run(second.ask("one", q))
    follow = asyncio.run(second.ask("two", Question(text="Repeat for this shopper")))
    assert "context" not in follow
    assert follow["events"][0]["tool"] == "read_brief"
    assert len(store.history()) == 2


def test_campaign_plan_prioritises_harm_before_exposure():
    study = default_plugin().study
    rows = [
        {"surface": "Search", "shopper": "Owner", "labels": {"absent": 2}},
        {"surface": "Assistant", "shopper": "Other machine", "labels": {"incompatible": 1}},
    ]
    report = planning_report(study, {"rows": rows, "reviewed": 3})
    assert "incompatible recommendation on Assistant" in report["answer"]
    assert report["strategy"]["missing"]


def test_structured_decaf_offers_exclude_caffeinated_variants_and_aggregators(monkeypatch):
    import json

    from gtm_lab.plugins.ai_visibility import uk_scan

    offer = {
        "@type": "Offer",
        "priceCurrency": "GBP",
        "price": "14.25",
        "availability": "https://schema.org/InStock",
    }
    item = {"@type": "Product", "name": "30 pods House Decaf", "sku": "DEC-30", "offers": offer}
    data = {
        "@type": "ProductGroup",
        "hasVariant": [
            item,
            {**item, "name": "30 pods Original", "sku": "OTHER"},
            {**item, "name": "Dark decaf beans"},
            {**item, "offers": {**offer, "priceCurrency": "USD"}},
        ],
    }
    html = (
        '<title>Coffee</title><script type="application/ld+json">' + json.dumps(data) + "</script>"
    )
    monkeypatch.setattr(uk_scan, "fetch", lambda url: html)
    check, _ = uk_scan.inspect("https://grind.co.uk/products/decaf-pods")
    assert [x.describe() for x in check.offers] == ["House decaf · DEC-30 · £14.25 · In stock"]
    assert not uk_scan.inspect("https://www.trolley.co.uk/product/decaf-pods/XXX")[0].offers
    assert not uk_scan.permitted("https://grind.co.uk.example.org/products/decaf-pods")
    assert not uk_scan.permitted("https://grind.co.uk/products/decaf-pods?forward=example")

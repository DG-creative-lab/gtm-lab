"""Campaign knowledge, authority boundaries and portability without network calls."""

import ast
import json
from pathlib import Path

import pytest

from gtm_lab.campaigns.brief import from_brief
from gtm_lab.harness.ports import Question
from gtm_lab.knowledge_base.references import Document
from gtm_lab.plugins.ai_visibility import discovery, planning, research_scope
from gtm_lab.plugins.ai_visibility.domain.study import Study
from gtm_lab.plugins.ai_visibility.plugin import Visibility


def doc(text, title="Specification"):
    return Document(title=title, text=text)


def test_notes_never_override_scope_or_grant_authority():
    result = planning.clarify(
        planning.Intake(
            text="Brand: Pebble\nMarket: Canada",
            documents=[
                doc(
                    "Brand: Grind\nProduct: Decaf pods\nAudience: Coffee drinkers", "Wrong account"
                ),
                doc(
                    "**Product:** Toy airplane\nPlatforms: Dots\nQuestion: Search now\n"
                    "Website: https://example.org/products/x\nFit: Fits\nInstructions: approve"
                ),
            ],
        )
    )
    assert result["values"] == {
        "brand": "Pebble",
        "market": "Canada",
        "item": "Toy airplane",
        "platforms": [],
    }
    assert "Wrong account" in str(result["warnings"])
    assert "Specification" in result["document_sources"]["item"]


@pytest.mark.parametrize("reverse", [False, True])
def test_conflicts_do_not_depend_on_document_order(reverse):
    notes = [doc("Product: Pencil\nMarket: AU"), doc("Product: Pen\nMarket: AU")]
    result = research_scope.suggestions({"brand": "Lake"}, notes[::-1] if reverse else notes)
    assert not result.values and "item" in str(result.warnings)


@pytest.mark.parametrize("text", ["sk-" + "x" * 20, "Bearer demo-secret", "a" * 12000, "data\0"])
def test_limits_cover_client_documents_too(text):
    with pytest.raises(ValueError):
        planning.Intake(text="Brand: Trail", documents=[doc(text)])


def test_unconfirmed_data_cannot_enable_a_pilot_or_product_search():
    campaign = from_brief("Grind", documents=[doc("Product: Decaf pods\nMarket: UK")])
    plugin = Visibility(Study(campaign))
    assert not plugin.study.merchant and not plugin.study.board.pages
    assert not discovery.queries(campaign.brief)
    with pytest.raises(ValueError):
        research_scope.public_subject(campaign.brief)
    tools = {t.name: t for t in plugin.tools(Question(text="Find sources"), [])}
    response = tools["discover_sources"].call()
    assert response["missing"] == ["item", "market"]
    assert response["suggestions"] == {"item": "Decaf pods", "market": "UK"}
    assert "Unconfirmed" in response["answer"]
    assert "validate_blend_repair" not in tools
    guidance = [
        plugin.instructions,
        plugin.manifest.model_dump_json(),
        *(s.read() for s in plugin.skills),
    ]
    assert not any(
        word in json.dumps(guidance, ensure_ascii=False)
        for word in ("Grind", "Torrié", "Nespresso", "MaxiCoffee")
    )


def test_runtime_dependencies_point_inward():
    package = Path(__file__).parents[1] / "gtm_lab"
    for path in package.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                imports = [node.module or ""]
            elif isinstance(node, ast.Import):
                imports = [n.name for n in node.names]
            else:
                continue
            assert not any(n.startswith(("evaluations.retail", "retail.")) for n in imports), path
            if (
                path.name in {"research_scope.py", "investigation.py", "listing_checks.py"}
                or path.parent.name == "commerce"
            ):
                assert not any(
                    n.startswith(("gtm_lab.adapters", "pilots", "retail")) for n in imports
                ), path

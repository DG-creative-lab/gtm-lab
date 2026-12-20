"""Expose only explicitly registered handlers to a turn."""

from functools import partial

from gtm_lab.harness.ports import Capability

from .handlers import Tools

# Only code installed here can be called. Never import a handler by manifest name.
HANDLERS = {
    method.__name__: method
    for method in (
        Tools.orchestrate_campaign,
        Tools.generate_queries,
        Tools.inspect_responses,
        Tools.compare_recommendations,
        Tools.assess_replication,
        Tools.analyse_shopper_occasions,
        Tools.test_product_content,
        Tools.optimise_variant_citations,
        Tools.estimate_commercial_impact,
        Tools.validate_blend_repair,
        Tools.diagnose_storefront,
        Tools.select_experiment,
        Tools.reconcile_recommendations,
        Tools.plan_campaign,
        Tools.resolve_research_scope,
        Tools.discover_sources,
        Tools.verify_coverage,
        Tools.resolve_products,
        Tools.read_brief,
        Tools.inspect_coverage,
        Tools.check_sources,
        Tools.compare_offers,
        Tools.discover_candidates,
        Tools.compare_candidate_coverage,
        Tools.validate_simulation,
        Tools.simulate_retrieval,
        Tools.interpret_shopper_intent,
        Tools.compare_discoverability,
        Tools.inspect_commerce_protocols,
        Tools.review_campaign_decision,
        Tools.simulate_interventions,
        Tools.simulate_storefront,
        Tools.inspect_merchant_readiness,
        Tools.compare_competitors,
        Tools.propose_hypotheses,
        Tools.test_copy,
        Tools.next_capture,
        Tools.plan_retest,
    )
}


def bind(study, question, reviewed, tools):
    context = Tools(study, question, reviewed)
    return [
        Capability(t.id, t.description, partial(HANDLERS[t.id], context), t.skill) for t in tools
    ]

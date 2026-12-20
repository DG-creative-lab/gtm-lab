"""Bind only installed, read-only handlers to this turn's case and observations."""

from gtm_lab.harness.ports import Capability
from gtm_lab.knowledge_base import references

from .. import (
    candidate_coverage,
    decisions,
    orchestration,
    reassessment,
    replication,
    research_scope,
)
from ..collection import query_report, response_report
from ..competitors import report
from ..discoverability import report as experiment_report
from ..discovery import research_report, supported, verification_report
from ..domain.study import Study
from ..evaluators import fit
from ..evaluators.coverage import coverage
from ..experiments import (
    blend_repair,
    citations,
    commercial,
    content,
    diagnosis,
    interventions,
    occasions,
    storefront,
    variant_probe,
    wording,
)
from ..feedback import reconcile
from ..holdout import report as validation_report
from ..identity import resolution_report
from ..intent import report as intent_report
from ..merchant import report as merchant_report
from ..planning import planning_report
from ..protocols import report as protocol_report
from ..recommendations import compare
from ..retrieval import report as simulation_report


class Tools:
    def __init__(self, study: Study, question, reviewed):
        self.study = study
        self.question = question
        self.reviewed = reviewed
        self.case = study.case_for(question.case)
        self.stats = coverage(study, reviewed)
        self.knowledge = study.knowledge

    def orchestrate_campaign(self):
        return orchestration.review(self)

    def discover_candidates(self):
        return candidate_coverage.report(self.study)

    def compare_candidate_coverage(self):
        return candidate_coverage.report(self.study, self.reviewed)

    def validate_simulation(self):
        return validation_report(self.study, self.reviewed)

    def simulate_retrieval(self):
        return simulation_report(self.study, self.reviewed)

    def interpret_shopper_intent(self):
        return intent_report(self.study)

    def compare_discoverability(self):
        return experiment_report(self.study, self.reviewed)

    def inspect_commerce_protocols(self):
        return protocol_report(self.study)

    def review_campaign_decision(self):
        return decisions.report(self.study, self.reviewed)

    def simulate_interventions(self):
        return interventions.report(self.study)

    def simulate_storefront(self):
        return storefront.report(self.study)

    def inspect_merchant_readiness(self):
        return merchant_report(self.study)

    def generate_queries(self):
        return query_report(self.study)

    def analyse_shopper_occasions(self):
        return occasions.report(self.study, self.reviewed)

    def test_product_content(self):
        return content.report(self.study, self.reviewed)

    def optimise_variant_citations(self):
        return citations.report(self.study, self.reviewed)

    def estimate_commercial_impact(self):
        return commercial.report(self.study, self.reviewed)

    def validate_blend_repair(self):
        return blend_repair.report(self.study, self.reviewed)

    def diagnose_storefront(self):
        return diagnosis.report(self.study, self.reviewed)

    def select_experiment(self):
        return variant_probe.report(self.study, self.reviewed)

    def reconcile_recommendations(self):
        return reassessment.report(self.study, self.reviewed, compact=True)

    def assess_replication(self):
        return replication.report(self.study, self.reviewed, compact=True)

    def compare_recommendations(self):
        return compare(self.study, self.reviewed, compact=True)

    def inspect_responses(self):
        from ..generation import summary

        if self.question.evidence:
            prompt = self.study.plan[self.question.evidence.slot]["prompt"]
            return summary(self.study, self.case, self.reviewed, prompt)
        if not self.study.merchant:
            return summary(self.study, self.case, self.reviewed)
        report = response_report(
            self.study, self.reviewed, reconcile(self.study, self.reviewed, self.study.board)
        )
        if self.study.experiments:
            more = summary(self.study, self.case, self.reviewed)
            report["answer"] += "\n" + more["answer"]
            report["experiments"] = more["experiments"]
            report["sources"].extend(more["sources"])
            report["campaign_evidence"] = more["campaign_evidence"]
        return report

    def plan_campaign(self):
        return planning_report(self.study, self.stats)

    def resolve_research_scope(self):
        report = research_scope.report(self.study.data)
        if not self.study.merchant:
            report["answer"] += (
                "\nRecorded storefront experiments apply only to the matching pilot. Use this project’s own listings and approved shopper questions."
            )
        return report

    def discover_sources(self):
        if not all(self.study.data.brief.get(k) for k in research_scope.PUBLIC):
            return self.resolve_research_scope()
        data = research_report(self.study.board, self.study.data.brief)
        pin = self.study.data.library
        if pin and pin.product.sources:
            data["answer"] += (
                "\nApproved leads from " + pin.summary() + ". Verify each claim before use."
            )
            data["answer"] += "".join(f"\n{s.label} · {s.url}" for s in pin.product.sources)
        return data

    def verify_coverage(self):
        return verification_report(self.study.board, self.study.data.brief)

    def resolve_products(self):
        return resolution_report(
            self.study.board, self.question.text, supported(self.study.data.brief)
        )

    def read_brief(self):
        return {
            "title": self.knowledge["brief"]["brand"],
            "answer": self.knowledge["brief"].get(
                "goal", "Which decision should this campaign inform?"
            ),
            "brief": self.knowledge["brief"],
            "profile": self.knowledge["profiles"][self.case],
        }

    def inspect_coverage(self):
        if not self.stats["planned"]:
            return {
                "title": "Consumer evidence",
                "answer": "No shopper questions planned yet. Add a question and platform to begin a study.",
                **self.stats,
            }
        count = self.stats["reviewed"]
        return dict(
            title="Consumer evidence",
            answer=f"{count} of {self.stats['planned']} planned answers reviewed. "
            + (
                "Check each surface and buying situation separately."
                if count
                else "No evidence yet. I can prepare the first question."
            ),
            **self.stats,
        )

    def check_sources(self):
        data = references.check_sources(self.knowledge)
        if pin := self.study.data.library:
            data["answer"] = pin.notes() + "\n\n" + data["answer"]
        return data

    def compare_competitors(self):
        return report(self.study, self.reviewed)

    def propose_hypotheses(self):
        return report(self.study, self.reviewed, ideas=True)

    def compare_offers(self):
        return fit.compare_offers(self.study, self.case)

    def test_copy(self):
        return wording.compare_copy(self.study, self.case)

    def next_capture(self):
        seen = self.study.indexed(self.reviewed)
        for key, slot in self.study.plan.items():
            if key not in seen and (self.study.data.replication or slot["case"] == self.case):
                return {
                    "title": f"{key} · {slot['surface']}",
                    "answer": slot["prompt"],
                    "slot": key,
                    "setup": "Use a fresh session. Record settings, time, product cards and the first answer. Redact personal details.",
                }
        return {
            "title": "Capture plan",
            "answer": "All planned answers for this situation have been reviewed."
            if any(row["case"] == self.case for row in self.study.plan.values())
            else "No question is scheduled for this shopper. Prepare an unbranded question and choose a platform.",
        }

    def plan_retest(self):
        return wording.plan_retest(self.study, self.stats)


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
    from functools import partial

    context = Tools(study, question, reviewed)
    return [
        Capability(t.id, t.description, partial(HANDLERS[t.id], context), t.skill) for t in tools
    ]

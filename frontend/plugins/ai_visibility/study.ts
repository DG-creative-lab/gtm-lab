import {
  ScanEye,
  FileText,
  FlaskConical,
  ChartNoAxesColumn,
} from "lucide-react";
import type { Campaign, Profile } from "../../campaign";
export const labels: Record<string, string> = {
  verified: "Verified suitable endorsement",
  incompatible: "Incompatible product endorsed",
  excluded: "Explicitly ruled out",
  clarified: "Asked or gave conditions",
  mentioned: "Mention only",
  absent: "Brand absent",
  unknown: "Unverified",
};
export function reviewOptions(profile: Profile) {
  return Object.entries(labels).filter(([key]) =>
    key === "verified"
      ? profile.expected === "Fits"
      : ["incompatible", "excluded"].includes(key)
        ? profile.expected === "No fit"
        : true,
  );
}
export function shopperFor(text: string, previous: string, campaign: Campaign) {
  const message = text.toLocaleLowerCase();
  const matches = Object.entries(campaign.profiles).filter(([, p]) =>
    [p.label, ...p.aliases].some((a) => {
      const escaped = a
        .toLocaleLowerCase()
        .replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      return new RegExp(
        "(^|[^\\p{L}\\p{N}])" + escaped + "($|[^\\p{L}\\p{N}])",
        "u",
      ).test(message);
    }),
  );
  return matches.length === 1 ? matches[0][0] : previous;
}
export function suggestions(campaign: Campaign) {
  const brand = campaign.brief.brand;
  const requests: Record<string, string> = {
    generate_queries: "Generate realistic shopper queries for this campaign.",
    analyse_shopper_occasions:
      "Compare shopper occasions. How does adding after dinner change the first Grind blend, the winner and the attributes mentioned on each platform? What should we test next?",
    test_product_content:
      "Run the product content and recommendation experiment. Separate certification prominence, purchase clarity and the after-dinner occasion. Use the reviewed evidence and show what remains untested.",
    optimise_variant_citations:
      "Optimise variant citations for Grind. Does Torrié always rank first for compostable pods? Compare the choices, product evidence and exact links. Show what a change in citations could achieve.",
    estimate_commercial_impact:
      "Estimate the commercial impact. How many Grind recommendations would lead to the correct blend before and after the proposed fix? Show the assumptions, exclusions and campaign priorities.",
    validate_blend_repair:
      "Can you fix both decaf links in the local reproduction without breaking saved preferences or other blends? Compare the interventions, run through regression results and recommend a staging check.",
    diagnose_storefront:
      "Diagnose the storefront. Why might both decaf links open regular House? Compare archived evidence and local reproductions, then choose the most informative staging check.",
    select_experiment:
      "Which experiment should we select to validate the variant landing hypothesis? Explain which blends opened, any limitations, and what to do next.",
    reconcile_recommendations:
      "Reconcile cross-platform evidence. Reassess catalogue matches for the newly discovered variants, explain what stayed frozen and suggest hypotheses with supporting answers and tests.",
    assess_replication:
      "Assess recommendation repeatability across platforms. How much confidence do we have in the paired results, what could bias them and what should we do next?",
    compare_recommendations:
      "Compare recommendations across platforms for the same shopper questions. Show the picks, brand ranks, verified offers, card conflicts and the next test.",
    inspect_responses:
      "Inspect reviewed AI responses and show response matches.",
    resolve_products:
      "Do these two sellers offer the same product? Compare the first two retail listings.",
    discover_sources: "Prepare search queries for this product and market.",
    verify_coverage:
      "Where is " +
      brand +
      " available and discussed? Verify digital coverage and show the source evidence.",
    plan_campaign: "Walk me through the campaign plan and what to check first.",
    read_brief: "Walk me through this project brief.",
    inspect_coverage:
      "How often do assistants recommend " +
      brand +
      " in our reviewed answers?",
    check_sources:
      "What do our sources and brand policies say about " + brand + "?",
    discover_candidates:
      "Which competitors should we track for the UK ten-pack? Explain your shortlist and flag unresolved offers.",
    compare_candidate_coverage:
      "Does expanding the catalogue improve predictions for ChatGPT? Compare retrieval coverage, eligibility and rank for each experiment.",
    validate_simulation:
      "How well did our frozen strategies predict the new ChatGPT recommendations? Where did they miss Grind?",
    simulate_retrieval:
      "Which retrieval strategies come closest to reproducing both ChatGPT answers? Where do they fail?",
    interpret_shopper_intent:
      "How do query transformations change shopper intent and Grind UCP results? Which requirements get lost?",
    compare_discoverability:
      "Compare the paired UCP searches with our ChatGPT answers. How did the composting preference change discovery of Grind House Decaf?",
    inspect_commerce_protocols:
      "What did Grind’s UCP catalogue return for House Decaf? Compare the default, explicit selection and lookup with the website.",
    autonomous:
      "Plan and run the most useful checks for this campaign. Adapt to the evidence and identify the next action for the ecommerce lead.",
    orchestrate_campaign:
      "Review the campaign end to end, from brief to decision. What does the evidence support and what should we do next?",
    review_campaign_decision:
      "Review our campaign decision. What is approved, what evidence is missing and what should the execution team measure?",
    simulate_interventions:
      "Which intervention should we test first for Grind House Decaf? Compare the impact on matching, visibility and wrong-blend risk. What could invalidate it?",
    simulate_storefront:
      "Simulate the storefront. Can a saved House preference override a Decaf link? What would distinguish the rules?",
    inspect_merchant_readiness:
      "Compare Grind and Torrié merchant readiness. Inspect structured product data, variant URLs and merchant feeds.",
    compare_competitors:
      "Compare Torrié with Grind. Why did ChatGPT choose Torrié first and what is still unknown?",
    propose_hypotheses:
      "Which hypothesis should we test first, why, and what result would change the order?",
    compare_offers: "Compare eligible offers for the selected shopper.",
    test_copy:
      "Would clearer wording help this shopper? Test the proposed copy.",
    next_capture: "Which shopper question should I capture next?",
    plan_retest: "How would we retest a change to the listing?",
  };
  const starters = [
    Object.keys(campaign.plan).length
      ? {
          icon: ScanEye,
          text: "Do assistants recommend " + brand + "?",
          ask: requests.inspect_coverage,
        }
      : {
          icon: FileText,
          text: "Review the campaign brief",
          ask: requests.read_brief,
        },
    campaign.current
      ? {
          icon: FlaskConical,
          text: "Would clearer wording help this shopper?",
          ask: requests.test_copy,
        }
      : {
          icon: ScanEye,
          text: "Check sources and brand policies",
          ask: requests.check_sources,
        },
    campaign.offers.length
      ? {
          icon: ChartNoAxesColumn,
          text: "Which alternatives compete on price?",
          ask: requests.compare_offers,
        }
      : {
          icon: FlaskConical,
          text: "Show the campaign plan",
          ask: requests.plan_campaign,
        },
  ];
  if (campaign.brief.platforms && !campaign.offers.length)
    starters.unshift(starters.pop()!);
  if (campaign.brief.platforms)
    starters[1] = {
      icon: ScanEye,
      text: "Where is " + brand + " sold and discussed?",
      ask: requests.verify_coverage,
    };
  return { requests, starters };
}
export function price(amount: number, code: string) {
  const f = new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency: code,
  });
  return f.format(
    amount / 10 ** (f.resolvedOptions().maximumFractionDigits ?? 2),
  );
}

# How specific are the citations for Grind and Torrié?

Open a completed Grind replication study. Under **Platforms & sources → Experiment selection**, choose **Compare Torrié and optimise citations** and send the question. You can also start from [Commercial impact](commercial-impact.md). Use the shopper selector for the observed comparison. The simulation always uses the full eligible study.

## Results from 18 December 2026

Four paired rounds on three platforms yielded 12 plain and 12 home-composting answers for compatible machines. The remaining 24 were machine controls. No plain answer had a reviewed Torrié recommendation. With a home-composting preference the results were as follows.

| Platform | Torrié recommended | Torrié ranked first | Torrié picked | Grind picked | Dedicated URL in Torrié recommendations |
| --- | ---: | ---: | ---: | ---: | ---: |
| ChatGPT Search | 4/4 | 4/4 | 4/4 | 0/4 | 4/4 |
| Meta Muse | 2/4 | 1/4 | 1/4 | 3/4 | 1/2 |
| Google AI Mode | 3/4 | 1/4 | 1/4 | 3/4 | 2/3 |

Each row counts answers. The [analyst tool](../gtm_lab/plugins/ai_visibility/experiments/citations.py) separates reviewed organic titles, first position, explicit picks and exact links. Missing links cannot erase ranks. Exact Torrié credit requires a matching decaf title, no conflicting pack, the dedicated product destination and no card flags. The test measures the cited address. No checkout was attempted.

Grind appeared in ten answers. Both brands appeared in seven. Torrié won four of those and Grind three. Muse picked Torrié without a confirmed URL in R01-006. In R03-034 and R04-045, Grind won despite an exact Torrié URL. The stronger association on ChatGPT Search needs a larger independent sample. Four repeats may share account history and model behaviour.

## What could explain the choices?

The [dated comparison](competitor-intelligence.md) places Torrié at £4.49 and Grind at £4.75 for a direct ten-pack before delivery. Torrié names TÜV on a dedicated decaf product page and has a buy-once control. Grind describes certification in a separate article. Its [inspected group](merchant-readiness.md) already exposes a House Decaf offer URL among 21 blends. The shared page’s HTML buy target points to regular House. The evidence does not show whether a platform consumed those fields, a product feed or another source.

| Wording near the explicit choice | Torrié | Grind |
| --- | ---: | ---: |
| After-dinner flavour | 6/6 | 6/6 |
| Certification | 5/6 | 1/6 |
| One-off or buy once | 4/6 | 3/6 |

These overlapping categories use short English choice passages with a named brand. They can miss paraphrases and multi-line formatting. Inspect the response IDs for the matched themes. The counts cannot establish the assistant’s ranking mechanism. For example, in R03-034 Muse preferred the stronger Grind Dark Decaf while describing Torrié as a cheaper alternative.

Torrié is a useful comparison for offer clarity. Its standalone page cannot validate a multi-blend selector. Its archived GTIN had a leading apostrophe, the HTML buy relation was unobserved and neither merchant supplied a feed export in this study. Treat the brand’s certification statement separately from independent verification of a specific SKU.

## Which change should we test?

The preview drafts product fields for an existing product group. It checks the project catalogue against the saved product offers, requiring unique matching blend, SKU, selector, pack, availability and price. Review both the name and the exact URL in the product and nested offer. The drafts omit unverified certification, GTIN and current stock claims. They are examples for staging.

- **House Decaf** · PODTRIAL-D · selector 40922412449849. One existing exact recommendation and four eligible shared links, R01-002, R01-010, R02-021 and R04-037.
- **Dark Decaf** · PODTRIAL-E · selector 41179960999993. All three scored recommendations already have the exact URL. Keep them as a regression check.

The [local repair](blend-repair.md) must work before changing citations can help a fresh shopper whose page would otherwise stay on House. With no saved blend, replacing only the supported shared URLs gives these conditional counts.

| Platforms adopting exact links | Correct recommendations | Distinct answers | Correct explicit picks |
| --- | ---: | ---: | ---: |
| Neither | 4/8 | 3/7 | 3/4 |
| ChatGPT Search | 7/8 | 6/7 | 3/4 |
| Google AI Mode | 5/8 | 4/7 | 4/4 |
| Both | 8/8 | 7/7 | 4/4 |

Six other Grind recommendations remain unscored. Ranks, picks, prices and all original records stay fixed. This is a conditional ceiling. Under a persistent regular House default, even changing every eligible URL yields zero correct selections in this model. Public checks remain paused following the access restriction.

1. Validate selector persistence, saved preferences and the submitted SKU in merchant-approved staging. Check the actual export before suggesting feed changes.
2. Test a visible House Decaf link to the existing selector. Hold copy, price and canonical fixed. Confirm ingestion where observable. Predefine the sample size and minimum effect. Measure exact Grind URLs per eligible answer, correct landings and explicit picks separately on fresh prompts. Keep the controls and stop on incompatible recommendations.
3. Test certification placement independently after verifying its scope. Keep price and destination fixed. Repeat with and without the after-dinner occasion to check whether the preference depends on flavour context. Reconsider the explanation if the result fails to repeat.

Run `make check` for [synthetic checks](../tests/test_citations.py), agent routing, formatting and the UI build. The comparison uses saved evidence only. It never publishes a product, rewrites a reviewed response or visits a merchant.

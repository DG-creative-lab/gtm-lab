# Which recommendations would open the intended blend?

In a frozen Grind study, open **Platforms & sources → Experiment selection → Estimate commercial impact**. Send the draft to the analyst. You can also start from the [local repair](blend-repair.md) or ask “How many recommendations would lead to the correct blend before and after the proposed fix?”

## What the 48 answers tell us

The four-round UK study compared two Nespresso Original questions, with and without a preference for home composting. The other 24 responses tested an unknown machine or Vertuo. One control included a conditional Grind pick. Controls stay outside the estimate.

Twelve compatible answers contained 14 Grind-related recommendations. Eight recommendations across seven answers could be tied to reviewed ten-pack variants without an offer conflict. All eight came from the compostability question. We hold the responses, links and ranks fixed.

| Source | Suitable answers | Related recommendations | Exact links | Shared links | Unscored | Correct before → after, if House persists and no blend is saved |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| ChatGPT Search | 8 | 3 | 0 | 3 | 0 | 0 → 0 of 3 |
| Meta Muse | 8 | 5 | 4 | 0 | 1 | 0 → 4 of 4 |
| Google AI Mode | 8 | 6 | 0 | 1 | 5 | 0 → 0 of 1 |
| Total | 24 | 14 | 4 | 4 | 6 | 0 → 4 of 8 |

Muse picked Dark Decaf in R02-013, R03-034 and R04-041. R02-013 also linked to House Decaf. The four correct links would therefore cover three answers and three of the four scorable explicit picks. ChatGPT Search and Google linked to the shared page for four other House Decaf recommendations.

The six exclusions are three missing URLs, a disputed price and seller on a shared page, a Waitrose price discrepancy and an unresolved Ocado card with inconsistent attribution. Each appears in the report with its slot. An answer may contain both a scorable link and a disputed card. Unscored outcomes remain unknown.

## How to interpret the simulation

One browser profile showed regular House at both direct URLs and on the shared page. Its saved preferences and the time at which the page settled were unknown. The controlled fresh check stopped on an access restriction. Keep public checks paused. No shopper clicks were recorded.

Try **Apply the link late** with no saved blend. If the controls correct themselves before the shopper acts, the final count stays at four of eight. Try **Saved blend wins** with House Decaf saved. The count goes from five to eight because the shared page happens to match the saved choice. The URL itself still specifies no blend. These scenarios have no assigned probabilities.

The [estimator](../gtm_lab/plugins/ai_visibility/experiments/commercial.py) replays the full reassessment and uses the same SKU, seller, pack, selector and conflict checks as experiment selection. It checks the [diagnosis](storefront-diagnosis.md) and regression evidence before comparing the settled states under five behaviours and three histories. The aligned trace represents the passing render and startup policy. Every answer counts at most once towards reach. An explicit pick must itself land correctly. Incomplete rounds, incompatible answers, stale regression evidence or missing reviewed destinations block the estimate.

## Campaign decision

1. Ask Grind engineering to test both Muse selectors in merchant-approved staging. Compare fresh and saved profiles. Check the displayed blend, submitted SKU and preserved preference. Hold the repair if the current theme already passes. Roll back on a regression.
2. Investigate the shared citations separately. Even a working selector cannot infer the intended blend from the shared URL. Once the destination works, test variant-specific product links and rerun the questions on a new sample. Track citation changes separately from landing accuracy.
3. Resolve seller, pack and price disagreements before counting additional links. For commercial measurement, compare qualified referral traffic, correct SKU selection, basket additions and orders against a control. These 48 answers cannot establish incremental sales or improved rankings.

The [synthetic tests](../tests/test_commercial.py) run with `make check`. The local demo report uses project evidence. The underlying shopper transcripts are outside version control.

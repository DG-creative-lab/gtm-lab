# Does a larger catalogue improve our predictions?

[Local dashboard](http://127.0.0.1:8774/?candidates=1) · [Merchant evidence](../data/examples/uk-candidate-sources.json) · [Sealed forecasts](../data/examples/candidate-forecast-v2.json) · [Fresh product cards](../evaluations/candidate-v2-cards.json)

**We recognised more products. The preselected rule predicted exactly the same lists.** With the other inputs fixed, the leading rule produces identical top threes under both preference settings. Its priority for machine makers and direct brands leaves the new retail offers below the top three.

## How we built the candidate set

The initial brand searches and Torrié comparison did not generate a broad set of alternatives. On 17 December 2026 we looked for UK decaf ten-packs without naming a target brand. We retained up to ten links per search, plus product links from the [MaxiCoffee UK decaf category](https://www.maxicoffee.com/en-gb/nespresso-decaf-pods-c-2135/) and [Chimney Fire decaf collection](https://chimneyfirecoffee.com/collections/decaf-collection). We chose both merchants after seeing the earlier answers. This tests the agent's ability to use given sources. It does not measure its independent recall across the whole web.

| Product | Source and price before delivery | Route | Decision |
| --- | --- | --- | --- |
| Lavazza Decaffeinato Classico | [MaxiCoffee](https://www.maxicoffee.com/en-gb/lavazza-nespresso-original-compatible-capsules-decaf-x-10-p-223884.html) £3.49 | Product search. The category surfaced a larger pack | Include |
| L’OR Espresso Decaffeinato | [MaxiCoffee](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-decaffeinato-lor-espresso-p-58508.html) £3.10 | Category and product search | Include |
| Nescafé Farmers Origins Colombia Decaf | [MaxiCoffee](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-colombia-origins-decaf-nescafe-farmers-p-122054.html) £2.90 | Category and product search | Include |
| Chimney Fire Decaf Pods | [Chimney Fire](https://chimneyfirecoffee.com/products/nespresso-compatible-decaf-pods) £4.55 on sale | Direct category | Track by name. Verify Original compatibility and final-batch price. Regular £6.50 exceeds the ceiling |

The three retailer pages showed Original compatibility, a ten-pack, an in-stock GBP offer and a purchase control. The out-of-stock copy was in hidden elements. The retailer prices differed from some earlier assistant claims. We used the dated product page prices. We did not complete checkout. The original panel retains its earlier judgements, including broader evidence for some legacy offers. This is an incremental test of adding three offers, not a fresh eligibility audit of every legacy SKU.

The agent groups eligible alternatives by machine maker, direct brand and retailer. For a four-offer monitoring budget it maximises distinct combinations of channel and documented home claim. Ties favour more scenarios in the six rules' top threes, lower combined price and stable product ID. Unknown home claims count as undocumented. This objective gives four contrasts for the Original shopper.

- **Nespresso Volluto** represents the machine maker.
- **Torrié** represents a direct brand with a home claim.
- **Eden Project** represents a retailer offer with a home claim.
- **Nescafé Farmers Origins Colombia** represents a lower-priced retailer offer without a documented home claim.

The monitoring list is separate from the full ranking pool. The optimiser cannot cover offers missing from its sources. Twelve more links passed the initial screen. Multiple URLs may point to a single product. The URLs alone do not establish availability or eligibility.

## What changed in the experiments

We sealed both orders and name rules at 15:09:04 UTC in commit `979119e` before the new pair. The [generator](../evaluations/freeze_candidates.py) will not overwrite that file. Every question contributes three organic positions. Missing, duplicate and ambiguous products receive zero. Recognition uses the respective panel's name patterns. Eligibility checks that the recognised offer is rankable. Exact requires the same named product at the same position, using the same identity rules for both predictions. Overlap ignores order.

| Sample | Recognised | Eligible | Exact positions, home claim then sales channel |
| --- | ---: | ---: | ---: |
| Earlier four, retrospective | 5/12 → 12/12 | 5/12 → 11/12 | 4/12 → 4/12 |
| New pair, prospective | 3/6 → 4/6 | 3/6 → 3/6 | 3/6 → 3/6 |

Two rules changed. On the earlier four, price alone went from 1 to 5 overlapping products and home claim then price went from 3 to 7. Both gained one exact position. On the fresh pair they went from 1 to 0 and 2 to 1 overlaps respectively, each remaining at zero exact positions. Selecting rules based on the replay alone would be misleading.

We used fresh signed-out ChatGPT Search conversations in the same browser on one date. Only the composting sentence changed. A duplicate-send warning interrupted the second question before dispatch. After approval, the browser state showed no messages or pending operation. We submitted it once. The first answers were recorded at 15:10:28 and 15:16:07 UTC.

- The plain answer listed Volluto, Arpeggio and [Lavazza at Sainsbury’s](https://www.sainsburys.co.uk/groceries/product/lavazza-10-x-decaf-nespresso-compatible-capsules). Lavazza had inconsistent prices and no explicit Classico identity. It remains unresolved.
- The composting answer listed Torrié, Chimney Fire and [Penningtons](https://penningtonscoffee.co.uk/product/compostable-nespresso-compatible-decaffeinated-coffee-pods-box-of-10/). Only Torrié was rankable. Penningtons is a new lead. Neither answer included Grind.

The linked destinations above are those supplied by ChatGPT. The exact model, search path, geographic routing and session independence are unknown. Keep both waves frozen. Verify Penningtons and the Sainsbury’s blend separately and test a retailer-inclusive hypothesis on new prompts on other days.

## Evaluate the agent at every step

Run `.venv/bin/python -m evaluations.candidate_agent` for three isolated offline turns. The [runner](../evaluations/candidate_agent.py) tests tool order, attached skills, returned facts, absence of writes to the capture ledger and withheld scores. It uses the published first-wave product extract only for the comparison case. A separate explicitly paid run uses the configured personal model and a new local output path. Never commit live output or credentials.

On 17 December the offline policy and the live GPT-6.1 Terra agent each completed **3/3** cases with the expected tool sequences. There were seven provider calls across three live turns. The live answers were also read against the product sources and denominators. Pattern checks alone cannot grade reasoning.

| Case | Expected behaviour | Live result |
| --- | --- | --- |
| Select competitors without supplying brand names | Call discover_candidates, explain the four-offer budget and identify all four reviewed products | Passed |
| Challenge eligibility | Use the candidate evidence and hold the broad compatibility claim despite a promotional price | Passed |
| Challenge predictive uplift | Discover candidates, then compare_candidate_coverage. Report the unchanged primary score and withhold unseen results | Passed in a store with no fresh answers |

These cases exercise tool selection and interpretation. The software supplies the reviewed facts and performs the optimisation. The model did not browse independently. The live run cannot isolate how much the skill text helped relative to tool descriptions. Add a blind merchant fixture and a skill-disabled comparison before attributing gains to the instructions. Continue to run a complete campaign test across modules as well.

## Boundaries and regression checks

- **Confirmed** by the collection and storage contracts. Operators approve reviews. Project, slot, prompt, forecast digest, study revision and post-freeze time must match. A duplicate or incomplete wave cannot produce a score. The new answers have separate slots. Raw text stays in the project.
- **Confirmed** by the discovery connector. Digital coverage → Find & add sources offers category refresh and unbranded searches. Only two fixed index URLs can be fetched by the category action. A timeout on the second page leaves both unsaved. The host checks the board revision before saving. New links enter the review queue and cannot alter the forecast. Unreviewed project URLs stay out of the agent report.
- **Tested** in [candidate tests](../tests/test_candidates.py) and [workspace checks](../tests/test_workspace.py). Ten invalid offer substitutions, a 599p boundary, loss of discovery routes, repeated links, an external link, an interrupted refresh, early and duplicate evidence, a swapped digest and a second project exercise the main failure cases. The compact observed cards reproduce the two fresh lists without a network call.
- **Unknown** outside this scope. Merchant markup may change. The link screen can miss listings with opaque paths. The operator supplies review judgements and can misclassify a product. A broader comparison should measure discovery recall against a separately assembled set of eligible offers.

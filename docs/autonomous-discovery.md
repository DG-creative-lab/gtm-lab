# Can the agent discover competitors from a brief alone?

[Open the two runs](http://127.0.0.1:8774/?evaluation=blind) · [Frozen brief](../data/examples/blind-brief.json) · [Research protocol](../evaluations/blind/protocol.md) · [Analyst skill](../gtm_lab/plugins/ai_visibility/retail/SKILL.md)

## First test · Waitrose UK, 17 December 2026

Fieldstone Pantry is a fictional launch. Find plain dried durum spaghetti in a single 500g pack at £2.25 or less. Organic and store brands qualify. This task moves outside the project's existing coffee catalogue.

Before the analyst ran, the evaluator reviewed the [retailer category](https://www.waitrose.com/ecom/shop/browse/groceries/food_cupboard/rice_pasta_and_pulses/pasta/spaghetti) and checked plausible products against individual listings. The [reference](../evaluations/blind/reference.json) records 11 decisions, including seven exclusions. Both paths share one retailer. The evaluation is independent of the model's answer but has no second human adjudicator. The category can omit products. Availability means the retailer indicated stock without postcode or checkout checks.

The analyst received just the brief, instructions and two tools. It chose search terms, requested listing IDs in batches and made the shortlist. It could not read the reference, past chats, campaign evidence, files or arbitrary URLs. A separate check evaluated each proposed ID. The scorer ran after the decision.

## What happened

| Run | Search | Product reads | Model requests | Input / cached / output tokens | Time |
| --- | --- | ---: | ---: | ---: | ---: |
| [Live](../evaluations/blind/live.json) | Three failed attempts | 0 | 4 | 2,438 / 0 / 126 | 27.09 s |
| [Diagnostic](../evaluations/blind/diagnostic.json) | One saved page, two unavailable terms | 5 | 5 | 9,809 / 6,203 / 305 | 23.54 s |

**Live discovery is unproven.** Searches for spaghetti, dried spaghetti and pasta failed. The agent declined to guess. The original connector collapsed failures into one message, so the cause is unknown. Subsequent errors distinguish HTTP status, timeouts, network failures, invalid terms and unexpected content. No precision or recall is assigned to the failed run.

**The diagnostic isolates selection and verification.** It used the same skill and model in a fresh context with an [unfiltered snapshot](../evaluations/blind/search.json) of the first 40 results for spaghetti. The saved-search adapter could only answer that term. No additional search went online. The agent chose five pages to open live and excluded Crosta & Mollica, above budget with a price conflict. Its proposed four offers were the four eligible reference listings.

| Reference offer | Category price | Agent | Automated decision |
| --- | ---: | --- | --- |
| [Essential](https://www.waitrose.com/ecom/products/essential-spaghetti/017133-8263-8264) | £0.70 | Proposed | Accepted |
| [Waitrose](https://www.waitrose.com/ecom/products/waitrose-spaghetti/841083-728062-728063) | £1.65 | Proposed | Accepted |
| [Duchy Organic](https://www.waitrose.com/ecom/products/duchy-organic-spaghetti/073467-37276-37277) | £1.95 | Proposed | Accepted |
| [De Cecco](https://www.waitrose.com/ecom/products/de-cecco-spaghetti/008974-4285-4286) | £2.05 | Proposed | Held for review |

Proposed precision and recall were both 4/4. Accepted precision was 3/3 and recall was 3/4. Neither set had unsupported proposals, false positives or unjudged offers. Unknown IDs are reported separately and count against the conservative precision estimate. Repeated IDs count once. The evidence check looks for dry, dried or drying in descriptive or storage text. De Cecco's storage instructions warn against dampness. The check missed it. Storage language alone is also weak affirmative evidence, as in Essential's case.

Keep this score fixed. Before changing the check, create a new test with shelf-stable pasta lacking explicit drying terms and fresh alternatives carrying similar storage advice. Test live connectivity separately. A successful saved-page score cannot establish open-web coverage, generalisation across retailers or consumer recommendation frequency.

## How to inspect or run the study

Run the following offline from the repository root.

```sh
.venv/bin/python -m evaluations.blind_score evaluations/blind/diagnostic.json
.venv/bin/python -m pytest -q tests/test_blind_discovery.py
```

Running the scorer without arguments prints the demo data. Tests compare it with the bundled dashboard. The scorer checks the frozen input hashes, budget, listing provenance and agreement between stored and recomputed decisions. The stored facts and page digests support decision replay. Full merchant HTML is excluded. The historical diagnostic now serves as a regression case.

Live research is an operator action using the configured personal connection. Opening the evaluation never triggers it. Only run the following with a new approved budget and a brief suitable for external processing. Choose an unused output path.

```sh
mkdir -p .local/evaluations
.venv/bin/python -m gtm_lab.plugins.ai_visibility.retail --brief data/examples/blind-brief.json --output .local/evaluations/new-run.json --allow-paid
```

The model can make up to five requests, three short retailer searches and twelve distinct listing reads. Failed reads consume budget. The connector checks returned IDs, embedded product data, structured offers, GBP price, quantity and stock. The brief sets brand, product, grams, price and qualitative constraints. Only spaghetti has an additional category-specific rule today. Other qualitative comparisons depend on the analyst and require review before use. The module is isolated from project chat and never updates the client catalogue automatically.

Adding `--saved-search evaluations/blind/search.json` still incurs model usage and live listing reads. A fresh blind study needs a new sealed brief and independently collected reference before the next agent run.

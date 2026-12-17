# How much confidence can Grind place in this competitor list?

[Explore the sample](http://127.0.0.1:8774/?evaluation=retail) · [Shopper brief](../data/examples/grind-retail.json) · [Live record](../evaluations/retail_run.json) · [Reference controls](../evaluations/retail_reference.json)

**Use these offers for a first comparison. Keep discovery open.** On 17 December 2026 the agent inspected 12 of 23 candidates for Grind Decaf Eco Pods. Five of the six offers that passed came from one specialist. Removing that retailer also removes the only documented home compostability claim in this shortlist. The next useful experiment is to test an additional independent route for those five products and inspect the remaining plausible cards.

## What the agent found

The UK shopper wants one decaf ten-pack, explicitly compatible with Nespresso Original, for less than £6 before delivery. The merchant must show a one-off GBP offer in stock. The shopper prefers home compostability. A missing claim leaves that preference uncertain.

| UK route | Results read | Plausible | Inspected | Verified | Groups left without this retailer |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Waitrose](https://www.waitrose.com/ecom/shop/search?searchTerm=decaf+pods) | 14 | 9 | 6 | 1 | 5 |
| [MaxiCoffee UK](https://www.maxicoffee.com/en-gb/nespresso-decaf-pods-c-2135/) | 27 | 13 | 5 | 5 | 1 |
| [Coffee Supplies Direct](https://www.coffeesuppliesdirect.co.uk/search?q=nespresso+decaf) | 16 | 1 | 1 | 0 | 6 |

Counts refer to linked listings extracted from one public response per retailer. Search headers and later pages can differ. Retailers were chosen for accessible, structured UK evidence. Supermarket routes that did not return usable public pages during connector development, including Ocado, fall outside the live panel.

| Verified listing | Retailer | Price | Home claim |
| --- | --- | ---: | --- |
| [Lavazza Decaf](https://www.waitrose.com/ecom/products/lavazza-decaf-nespresso-compatible-capsules-x10/661699-778356-778357) | Waitrose | £4.45 | Unconfirmed |
| [Lugat Sueño Decaf](https://www.maxicoffee.com/en-gb/lugat-nespresso-original-compatible-capsules-sueno-decaf-x-10-p-24901.html) | MaxiCoffee UK | £3.20 | Unconfirmed |
| [Destination Organic Mild](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-organic-mild-decaffeinated-destination-p-90768.html) | MaxiCoffee UK | £5.30 | Home compostable |
| [Novell Organic Decaffeinato](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-organic-decaffeinato-novell-p-87833.html) | MaxiCoffee UK | £2.90 | Unconfirmed |
| [L’OR Espresso Decaffeinato](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-decaffeinato-lor-espresso-p-58508.html) | MaxiCoffee UK | £3.10 | Unconfirmed |
| [illy Classico Decaf](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-classico-roast-decaf-illy-p-128202.html) | MaxiCoffee UK | £3.59 | Unconfirmed |

The verifier held [Starbucks Espresso](https://www.waitrose.com/ecom/products/starbucks-by-nespresso-espresso-decaf-coffee-pods-10s/568299-752965-752966) for conflicting prices. Five other pages lacked explicit machine-line evidence. For example, [Caffè Nero](https://www.waitrose.com/ecom/products/caffe-nero-decaf-original-blend-10-capsules/867444-769589-769590) uses “Original Blend” as a product name. Holding a listing says what evidence we still need. It does not establish incompatibility.

## How confidence works

- **Offer evidence.** A model nomination counts only after a successful read and a passing verification for that seller. Each listing retains its own price, stock and preference evidence. The study cannot establish checkout, postcode availability, delivery, certification or continuing stock.
- **Product identity.** Normalise a unique, valid GTIN to 14 digits. Require exact agreement on case-folded name, brand and counts across the code group before linking verified offers from two retailers. Inconsistent records require review. This conservative rule can split the same product under different wording. Missing and multiple codes stay separate. The [Waitrose illy](https://www.waitrose.com/ecom/products/illy-decaf-espresso-capsules-10s/782381-793160-793161) and MaxiCoffee illy codes end in 8128 and 8142. The L’OR pair also has different codes. No verified product was corroborated across two sellers. Six groups remain provisional.
- **Sampling.** 12/23 plausible cards received usable reads (52%). Each seller can fail separately. Unknown coverage stays unknown when the denominator is zero. An unread lead cannot count as an absence. The screening heuristic can also miss products.
- **Dependence.** Remove each retailer from the recorded offers and count the remaining product groups without reallocating inspections. Worst retention was 1/6. The result measures exposure to losing a source. It gives no probability of UK completeness, no market share and no estimate of ChatGPT recommendation frequency.

## What was tested

Commit `1cbe9ed` froze the three routes, v1 rules and selected controls before the live model saw the brief. This was a familiar campaign. The researcher had seen some retailer pages and previous experiments. Only the model was blind to the labels. The agent used three model requests, three discovery reads and twelve product reads in 17.06s. Connector development and reference research were separate from those counts.

The [analyst skill](../gtm_lab/plugins/ai_visibility/retail/CROSS_RETAIL.md) asks the model to cover all three sources and allocate its inspections. The [adapters](../gtm_lab/plugins/ai_visibility/retail/shelves.py) supply fixed searches and one category. The [session](../gtm_lab/plugins/ai_visibility/retail/cross_retail.py) restricts reads to surfaced IDs, charges failed attempts and checks the primary offer. The model nominates offers from the extracted facts and issue flags. It receives no arbitrary URL tool. The operator CLI and saved dashboard keep research separate from project memory, customer answers and production rankings.

The [offline evaluator](../evaluations/cross_retail.py) found five of six preselected positive offers in the returned cards and four in the verified shortlist. The agent did not inspect [Nescafé Farmers Origins Colombia](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-colombia-origins-decaf-nescafe-farmers-p-122054.html). The MaxiCoffee shelf returned a 30-pack instead of the [previously reviewed Lavazza ten-pack](https://www.maxicoffee.com/en-gb/lavazza-nespresso-original-compatible-capsules-decaf-x-10-p-223884.html). The Waitrose Lavazza offer cannot substitute for a missing seller-specific ID. All five negative controls appeared and none was admitted. Lugat and Novell were outside the positive reference. The partial labels cannot establish overall precision or recall.

## Reproduce without paid calls

```sh
.venv/bin/python -m evaluations.cross_retail
.venv/bin/python -m pytest -q tests/test_cross_retail.py
```

These commands replay the saved structured observations. Raw HTML is excluded, so the evaluator cannot re-extract historical pages. Input hashes protect the published study from accidental edits. A new operator-approved run uses the retail CLI with `--cross-retail`, `--brief data/examples/grind-retail.json`, a fresh `--output` path and `--allow-paid`. The published evaluator is pinned to the original study.

The [tests](../tests/test_cross_retail.py) exercise the agent loop with two synthetic sellers sharing an item and a third timing out. They check six changes that remove corroboration, eight invalid evidence mutations, ten primary-offer failures, eight screening exclusions, three negative home claims, the shared budget and the frozen study. A test exposed a missed negation after the machine name. Version 2 checks that phrasing and negative home claims, and adds the confidence summary to future traces. These changes have only been tested offline. The original live run retains its v1 outcomes.

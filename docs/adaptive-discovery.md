# Adaptive discovery · Sous Chef UK

[Open the comparison](http://127.0.0.1:8774/?evaluation=blind) · [Frozen protocol](../evaluations/blind/sous-chef/adaptive.md) · [Agent instructions](../gtm_lab/plugins/ai_visibility/retail/ADAPTIVE.md) · [Live trace](../evaluations/blind/sous-chef/adaptive.json)

The [strategy selector follow-up](retrieval-strategy.md) tests when to continue a shelf and when to refine a query.

## Outcome on 17 December 2026

The agent recovered [Bret’s Garlic & Parsley Butter](https://www.souschef.co.uk/products/brets-garlic-parsley-butter-crisps) at £4.50 on its second read, inspected the exact 125g listing and recommended it. It missed [Bret’s Mushroom](https://www.souschef.co.uk/products/brets-mushroom-crisps). Four other verified offers appeared in both selections.

| Measure | [Keyword baseline](../evaluations/blind/sous-chef/live.json) | Adaptive |
| --- | ---: | ---: |
| Discovery reads | 3 | 3 |
| Card slots, including repeats | 54 | 54 |
| Distinct SKUs | 34 | 41 |
| Product pages inspected, maximum 12 | 5 | 8 |
| Accepted / eligible | 5 / 6 | 5 / 6 |
| Precision | 100% | 100% |
| Recall | 83.3% | 83.3% |
| Model requests | 5 | 5 |
| Input tokens including cached tokens | 10,274 | 9,560 |
| Cached input tokens | 5,934 | 5,251 |
| Output tokens | 213 | 218 |
| Elapsed seconds | 16.64 | 14.12 |

The [same brief](../data/examples/blind-crisps.json) asks for in-stock 125g potato crisps at £4.90 or less. The analyst had no reference labels, prior results, merchant links, brand clues or expected count. The team knew the earlier miss. This is a regression experiment on one retailer. The [79-card reference](../evaluations/blind/sous-chef/reference.json) came from the same category pages the new strategy could reach. Timing and retrieval order can change.

## How the agent decided where to look

The analyst starts with a keyword and receives new cards, screening candidates, overlap, unread candidates, remaining capacity and route codes. Each code identifies a same-site collection matching words from the brief or the next page of an observed route. The tool constructs the URL. It never accepts a model-supplied destination. Invalid attempts, failed pages and repeated routes consume budget. Inspection requires a surfaced ID and the same v2 variant, price, ingredients and stock checks as the baseline.

| Read | New listings | Repeats | New price and size candidates | New reference matches |
| --- | ---: | ---: | ---: | ---: |
| potato crisps | 18 | 0 | 2 | 2 |
| Crisps & Tortilla Chips, page 1 | 10 | 8 | 3 | 3 |
| Crisps & Tortilla Chips, page 2 | 13 | 5 | 4 | 0 |

**Online estimate.** The model inspected eight of nine distinct candidates passing the price and size screen (88.9%). Unknown sizes qualify for inspection. Five offers passed, three were out of stock and a corn tortilla product remained unchecked. Failed inspections stay unresolved. No estimate is given for an empty sample. Overlapping ranked pages are dependent, so retailer-wide recall stays unknown. The estimator has no access to the reference.

**Offline score.** The evaluator compares exact offer IDs after the run. The baseline allowed 40 cards but delivered 18 per search. We limited each adaptive page to the same 18 distinct cards in merchant order. The category pages contained 50 and 29 cards, leaving 32 and 11 outside the returned batches. In the recorded shelf order Garlic & Parsley Butter ranked 15th and Mushroom ranked 27th. Jumping to page two after 18 cards can leave a gap.

**Retrospective replay.** Using the first two adaptive batches and substituting the recorded “crisps” page for the third gives five eligible IDs. Substituting “crisps 125g” gives six. This reuses historical result sets and cannot predict which offers a live agent would inspect or accept. A fresh test could compare a size refinement with continuing through the remaining cards of the current category under identical limits.

## Reproduce

The dashboard and the following checks run offline.

```sh
.venv/bin/python -m evaluations.blind_score evaluations/blind/sous-chef/adaptive.json
.venv/bin/python -m pytest -q tests/test_adaptive.py
```

The no-argument scorer builds the combined dashboard. The evaluator checks the reference and baseline hashes, recorded route choices, deduplication, card counts, limits, coverage and verification outcomes. It cannot reconstruct the live HTML from a page digest or authenticate every upstream claim. The tests inject stale routes, wrong category identity, failed reads, duplicate results, missing sizes and inflated coverage.

For another authorised paid run, use a new output file with the operator CLI. The adaptive option currently supports Sous Chef UK only. Opening the dashboard never calls a model.

```sh
mkdir -p .local/evaluations
.venv/bin/python -m gtm_lab.plugins.ai_visibility.retail --brief data/examples/blind-crisps.json --adaptive --output .local/evaluations/new-adaptive.json --allow-paid
```

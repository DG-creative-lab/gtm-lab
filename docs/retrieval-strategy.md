# Which retrieval strategy should the agent use?

[Interactive comparison](http://127.0.0.1:8774/?evaluation=strategy) · [Policy](../gtm_lab/plugins/ai_visibility/retail/selection.py) · [Analyst instructions](../gtm_lab/plugins/ai_visibility/retail/SELECTION.md) · [Protocol](../evaluations/strategy/protocol.md)

## Decision rule

The selector reads the product and pack size from the brief. It sees only prior discovery events. The model requests the next batch without supplying URLs, then chooses which offers merit inspection and which ones to recommend. The software checks stock, identity, size and price. Only the offline evaluator reads reference labels.

| Observation | Next action |
| --- | --- |
| No evidence yet | Search for the product. |
| Three steps used or twelve candidates available | Stop discovery and leave capacity for inspection and the decision. |
| More new cards than repeats, at least one new candidate and more cards on the page | Read the next 18 from the cached page. |
| Relevant category link discovered and no shelf visited yet | Explore that category. |
| Productive page exhausted with a next link | Follow that page on the same source. |
| Low yield or high overlap | Try the product noun and pack size, then another relevant shelf or a broader noun if available. |
| No useful untried route | Stop. |

These rules apply in order. A cached continuation costs one step even though it makes no HTTP request. Only exposed IDs can be inspected. Discovery failures consume budget. The pack and price screen retains unknown sizes for inspection. The current selector is specific to the Sous Chef connector. It uses engineering heuristics and has no learned ranking weights.

## Fresh salt test · 17 December 2026

The selector was frozen in `fd3dbb3` before the new [brief](../data/examples/blind-salt.json) and [reference](../evaluations/strategy/reference.json) were committed in `14ecb4d`. A separate review of both pages of the [salt collection](https://www.souschef.co.uk/collections/salt) screened 57 shelf cards and checked seven listing pages covering eight candidate variants. Five 125g culinary salts were eligible at £6 or less. The analyst had no answer key, previous trace, merchant links or expected count. The evaluator and agent share a retailer. There was no second human adjudicator or postcode check.

| Live step | Distinct additions | Repeats | New screening candidates | New reference offers |
| --- | ---: | ---: | ---: | ---: |
| salt | 18 | 0 | 8 | 3 |
| Salt collection | 5 | 13 | 0 | 0 |
| salt 125g | 6 | 12 | 3 | 2 |

The size query added Marnoto Garlic and Oregano. The [single live run](../evaluations/strategy/live.json) found, inspected, proposed and admitted all five eligible IDs. Precision and recall were both 5/5. The agent inspected 11 listings among 29 distinct results. It had no unsupported or unjudged proposals and no failed reads. The inspected salted almonds were outside the shelf reference and were excluded. All 11 screened candidates were inspected. The total number of eligible products elsewhere remains unknown.

Usage was five model requests, three network discovery reads, eleven product reads and 16.57 seconds. Input included 4,040 cached tokens in 7,541 total. Output was 177 tokens.

### What changed after the run

The original v2 automatic checks flagged three 1kg listings with uncertain sizes and would have allowed salted almonds. The agent omitted all four. The saved coverage field records six mechanically supported listings, while the five admitted proposals are the actual outcome. The selector and scorer preserve those separate measures.

Offline changes normalise kilogram labels, check the main ingredient for culinary salt under v3 and distinguish pagination for a query and shelf sharing the same name. The five accepted offers still pass. No additional live test was run after these changes. The added guard can hold unfamiliar ingredient wording for review.

## Equal-budget replays

The first two batches stay fixed for each product. Each alternative uses 18 more cards. The two continuation snapshots come from separately collected public category pages. Their first 18 IDs match the corresponding live category results in order. Dates and ordering can change, so treat alternate paths as retrospective evidence only.

| Brief | Continue at card 19 | Next category page | Add 125g to the query |
| --- | ---: | ---: | ---: |
| Crisps, known case | **6/6 selected in replay** | 5/6 earlier run | 6/6 replay |
| Salt, fresh case | 4/5 replay | No matched batch | **5/5 selected live** |

On crisps, the category yielded three new candidates, so continuing through cards 19–36 surfaced Mushroom at position 27. The prior adaptive agent skipped it when moving to page two. On salt, continuation would have surfaced more distinct listings (38 versus 29) but missed Oregano. The two studies cannot establish a generally superior strategy. Replay scores measure retrieval alone. No alternative agent decisions were fabricated.

## Reproduction and failure checks

```sh
.venv/bin/python -m evaluations.retrieval_strategy
.venv/bin/python -m evaluations.blind_score evaluations/strategy/live.json
.venv/bin/python -m pytest -q tests/test_retrieval_strategy.py
```

All three commands are offline. The first regenerates the data for the dashboard. The tests compare that output to the served fixture, exercise the model loop with synthetic pages and check that edits to route decisions or offsets fail validation. Other controls cover overlap ties, failed reads, early stops, hidden IDs, a repeated-source name and conflicting mass labels. Page digests document capture identity but cannot independently reconstruct original HTML.

For a separately approved paid run, pass `--select` to the retail CLI with a fresh output path. The older `--adaptive` mode remains available. Neither opening the dashboard nor running the suite initiates paid activity.

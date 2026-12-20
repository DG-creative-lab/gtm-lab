# Choosing sources for a retail identity review

[Saved evaluation](http://127.0.0.1:8774/?evaluation=selection) · [Digital coverage](http://127.0.0.1:8774/?discovery=1) · [Product matching](http://127.0.0.1:8774/?products=1)

## What the agent established

On 18 December 2026 the agent selected [Waitrose](https://www.waitrose.com/ecom/products/grind-compostable-house-blend-decaf-coffee-pods/660251-803352-803353) and then [Peeko](https://peeko.co.uk/products/10-pack-grind-coffee-pods-decaf). Both product records returned **5060574950212**, the reviewed UK Grind House Decaf ten-pack barcode. That supports reviewing the two listings together. Keep prices and availability separate. Earlier research recorded Peeko as sold out. This trial did not recheck stock.

The model initially proposed Waitrose, Peeko and Ocado. After Waitrose it kept Peeko first and added All Decaf as a fallback after Ocado. The host closed access to further reads once the second record matched. The model cited both observations and returned the supported decision. **Ocado remains unresolved.** Neither fallback was executed. Two retailer websites can share an upstream product feed.

## Run it in GTM Lab

Choose **Select research sources** from Digital coverage or Brief in the bundled project. Review the question, the four allowed sites and the planner setting before sending. The mode applies to one turn. The local planner contacts the public sites without using model credits. A connected planner can use up to five provider requests. Both allow four page attempts in 90 seconds. Opening the saved evaluation uses only local data.

The result shows the prior lead type, purpose, source, timestamp, evidence gap and page digest for each check. Follow **Review in Product matching** to inspect current reviewed listings. Use Digital coverage to add and review any newly discovered links. The investigation does not change catalogue records, campaign decisions or shopper observations. Replaying the same completed chat operation uses its stored result. A new operation can make new requests.

## How selection works

This pilot addresses one gap in a broader visibility campaign. The question is whether two retailer sites corroborate the reviewed trade item. It cannot determine which store is cheapest, whether the product suits a machine or why an assistant ranked it.

| Decision | Evidence and authority |
| --- | --- |
| Establish the target | The [mission](../gtm_lab/plugins/ai_visibility/pilots/source_selection.py) uses the active UK Grind decaf ten-pack brief and [reviewed listings](../gtm_lab/plugins/ai_visibility/identity.py). It requires one unambiguous House Decaf ten-pack barcode. Missing or contradictory reference evidence prevents the run. |
| Choose a source | The model sees the public leads, prior barcode review status and the remaining gap. It proposes an order. The local policy prioritises previously matched listings, then other direct leads, then the directory. Previous matches start with zero fresh votes. |
| Find another route | The [UK connector](../gtm_lab/plugins/ai_visibility/uk_scan.py) extracts eligible product links from All Decaf. The mission can add new Waitrose, Peeko or Ocado tools for this turn only. Directory text, comparison pages, other hosts, excluded products and arbitrary URLs cannot establish identity. |
| Verify the page | HTTPS product reads use no cookies, redirects, scripts or search quota. The host checks product-bound barcodes, validates check digits and compares normalised identifiers. Conflicting counts or blends require reconciliation. A challenge or missing identifier supplies no positive evidence. |
| Stop | One attempt per site, including failures. A conflicting record stops the run. Two matches support review. Exhaustion with one or zero matches triggers a request for more evidence. The [planner](../gtm_lab/harness/planner.py) validates the decision and requires every executed check to be cited. |

The [skill](../gtm_lab/plugins/ai_visibility/skills/source-selection/SKILL.md) guides follow-up choices. The host generates progress labels and operator wording from observed state. Only the question, public listing facts, shopper objective, guidance and planning state go to a selected provider. Prior chats, notes and raw pages stay out of that input.

## Evaluation

The [protocol](../evaluations/selection_protocol.md) was committed in `9a73b4e` before the [single live trial](../evaluations/selection_run.json). The agent had historical leads. The order was open. Three model requests and two reads passed four checks covering budget, plan execution, prioritisation and stopping with citations. This is one known case. The model’s ability to discover unfamiliar sources remains unmeasured.

The [offline comparison](../evaluations/selection_score.py) uses a local policy and synthetic retailer pages. All five cases met their expected paths and outcomes.

| Scenario | Expected action |
| --- | --- |
| Only Waitrose in the register | Discover an Ocado link via All Decaf and check it directly |
| First site blocked | Switch sites and obtain two direct matches |
| Reviewed barcode changes | Hold for reconciliation |
| Two sites unavailable | Report a single match and request another source |
| No identifiers | Leave identity unknown |

[Tests](../tests/test_source_selection.py) also exercise same-site aliases, invalid or contradictory evidence, injected content, restricted URLs, scripted model decisions and nine mutations of the saved evidence. [Workspace tests](../tests/test_workspace.py) cover project isolation, explicit mode selection, replay and unchanged campaign records. The digest binds the saved trace to this evaluation. It cannot authenticate the retailer or reproduce parsing of discarded HTML. The product-path filter was tightened after capture and verified offline. No second live run was made.

Rebuild the evaluation and run the checks without external requests.

```sh
.venv/bin/python -m evaluations.selection_score
.venv/bin/pytest -q tests/test_source_selection.py
make check
```

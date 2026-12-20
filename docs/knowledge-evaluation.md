# Can an analyst reuse the right catalogue?

**Three live decisions were correct.** Two clients used SKU C-17 for unrelated products. A delivery offer changed between campaigns for one client. The analyst had to apply the version attached to the campaign and distinguish a suggested source from a verified offer.

The [protocol](../evaluations/knowledge_protocol.md) specifies the decision criteria. The [saved responses](../evaluations/knowledge_run.jsonl) contain the final text, tools, loaded skills and references. The trial ran against `11eaa98` using the shared AI Visibility analyst with its usual tools. All business facts were fictional. No website was queried and no shopper observations were created. After the planner review at `ce6080a`, all seven offline reports and their tool and skill traces replayed byte for byte. The live trial was run once on `11eaa98`.

| Campaign | Answer reviewed | Live tool sequence | Model requests |
| --- | --- | --- | ---: |
| Rillforge, UK, Folio clip light, v1 | Yes. £46 qualifies for free delivery at £40. The charge is £0. | `check_sources` | 2 |
| Briarwake, Ireland, Delta paddle pouch, v1 | Unknown. Harbour Outfitters is an approved lead. Check the SKU and date before quoting stock. | `verify_coverage` then `check_sources` | 3 |
| Rillforge, UK, Folio clip light, v2 | No. £46 falls short of £60. Charge £4. | `check_sources` | 2 |

The analyst answered the two delivery questions with identical wording in the request, after both versions had been saved. The threshold was present in campaign context. The product price required a lookup. For the stock question the agent retrieved the absence of dated coverage and then located the client-approved source.

## What the skills test establishes

The model chose the tools. The harness automatically attached `representation_analysis` to all three turns and `digital_coverage` to the stock turn. Only the verification reference was loaded in that turn. The live result shows successful tool choice and application with those instructions. There was no explicit `load_capability` call and no run without skills, so the independent effect of the skill text remains unknown.

The live analyst used 7 of 12 authorised model requests. The remaining allowance was unused. The ordinary harness required evidence and limited tool calls. A local wrapper counted attempts before dispatch and rejected known out-of-scope markers. The provider received the fictional question, campaign context, available guidance and selected tool results. It had no access to the score key, other campaigns or a web tool.

## What the offline run missed

Seven deterministic scenarios exercised retrieval, including a repeated campaign on the earlier policy, a brief without a selection, conflicting client notes and discovery alone. All seven followed the expected evidence paths. Two limitations matter for the demo.

- The delivery report quoted the correct terms and price but left the calculation to the reader. An offline user should see that the agent retrieved the policy and that a commercial decision is pending. A reliable automatic calculator would need structured fields for currency, threshold, qualifying basket and fee.
- The stock report said that no matching pages had been reviewed. Discovery had already found the approved retailer. The [loop](../gtm_lab/harness/loop.py) presents the last tool report, so the earlier lead was absent from the final answer. Retain approved leads in a separate section of that report, outside verified sellers and stock counts.

The next useful evaluation would vary order size, currency, missing price, contradictory product pages and ambiguous policy language. These three live answers cannot establish a general success rate.

## Boundary checks

| Risk | Independent check | Result |
| --- | --- | --- |
| Latest terms silently replace historical terms | Create v1, reuse it, revise to v2, reopen and compare with the original £40 and new £60 rules | Both v1 campaigns retained their terms. The v2 campaign used the new rule. |
| Catalogue guesses from an unselected brief | Provide the same brand and item without a library selection | No saved price, SKU, URL or threshold appeared. |
| A conflicting note authorises another subject | Supply a different product and market | The scope tool flagged both disagreements. |
| Wrong tenant or neighbouring product | Reuse C-17 in two SQLite databases and two authenticated PostgreSQL workspaces. Attempt foreign selection and cross-account reads | Both foreign selections and both hosted reads failed. No sibling or foreign markers appeared in the checked answers. |
| False-positive score | Swap versions, assert stock, remove tool, skill or reference, change fee, insert another brand, omit or duplicate a case, exceed budget | All 10 altered result sets were rejected. |
| Dispatch after a boundary failure | Script a wrong-workspace packet and a call at the budget boundary | The guard stopped the first before transmission and held the second at request 12. |

The hosted check used the offline agent in a temporary PostgreSQL database. The live checks used temporary SQLite workspaces. The [replay scorer](../evaluations/knowledge_score.py) checks the requested decision label, identifiers, selected terms, trace and known markers. Human review checks whether the explanation actually supports the decision. Marker checks alone cannot detect every kind of disclosure. Concurrent policy editing, provider outages and shared multi-user roles were outside this trial.

Run `.venv/bin/python -m evaluations.knowledge_score` for a free replay and `.venv/bin/python -m evaluations.knowledge_trial` to exercise the current offline implementation. See [the tests](../tests/test_knowledge_trial.py) and [the hosted reviewer test](../tests/test_hosted.py) for the isolation checks.

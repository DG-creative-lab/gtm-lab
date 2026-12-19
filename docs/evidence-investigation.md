# Investigating an accepted shopping answer

Open **Project brief → Campaign evidence → Web search** and accept the recorded result after review. Connect through the OpenRouter popup, then choose **Run paid investigation**. Connecting and opening the panel are free. The app requires an explicit confirmation for the investigation. The disposable pilot stays offline.

## What happens after approval

1. The server checks the project, campaign revision, shopper, question and accepted run ID. It reserves that run in storage before contacting a provider. Identical prompts for the same shopper share a reservation across platforms.
2. The investigator uses one OpenRouter request with at most one Exa search to look for the target product in the selected market. The query includes the original buying constraints. This is a separate, branded search. It cannot reconstruct the candidate set of the original unbranded request.
3. The app selects up to eight distinct product links from provider annotations across the saved and follow-up searches. It uses HTTPS, public-address checks, bounded reads and no redirects, browser cookies or JavaScript. It retains dated excerpts, a digest of the page response and a structured offer where the product identity, price and currency can be isolated. An inaccessible page is unresolved. A seller’s text can mention several variants, prices or stock states.
4. If any page was readable, a second OpenRouter request uses the original answer and the checked pages. The model gets no tools, prior analyst conversation, expected winner or reference conclusion. It must provide an answer excerpt for the first choice and a source ID and quotation for each listing check. The app checks these against the supplied text. This tests attribution. A reviewer still needs to judge product fit and whether each conclusion follows from the quote.
5. The report records a rival explanation, a proposed change to one variable, a metric and a result that would challenge the hypothesis. **Discuss findings** opens a scoped draft. Choose Offline to discuss saved evidence without additional paid requests. An investigation never fills a consumer observation slot and never changes any merchant listing.

Only URLs associated with the search provider’s annotations can become listing reads. Some valid store routes will fail the conservative product-path filter. The original source IDs use S and the follow-up uses F. Gaps in IDs are expected. An interrupted reservation older than five minutes or a failed investigation requires explicit confirmation to try again. Check provider activity before retrying. No automatic paid retry runs.

## First evaluation · UK backpacking kettles

The reviewer supplied the saved web answer and the Sea to Summit brief. The agent received no answer key. It used two paid requests and attempted six distinct pages. Four returned readable evidence. Replaying the saved report validated all four quoted references. No consumer assistant was queried.

| Check | Finding |
| --- | --- |
| First recommendation | The model selected OEX, the fourth citation. It correctly identified the recorded answer’s stated reason, a quoted 198 g weight. |
| Alternatives | The [Lifestyle listing](https://www.purelyoutdoors.co.uk/products/lifestyle-packflat-1l-kettle.html) supported £14.95 in the captured text. The [Fjern Spice listing](https://www.fjern.equipment/products/koko-1l-kettle-spice) showed £25 and out of stock in its structured offer. The saved answer had quoted £15 and availability. These snapshots cannot establish what was true when the answer was generated. |
| Gaps | The direct reader could not verify GO Outdoors or Anglia. The [X-Pot page](https://www.epikmoto.com/products/sea-to-summit-x-pot-kettle-1-3-litre) had multiple sizes and a sold-out label. Its exact variant availability and fit for a roughly one-litre request remain uncertain. |
| Hypothesis | With the target present among the candidates, showing it as available could increase its recommendation rate. Randomise the order of paired trials and change only stock status in the supplied evidence. Equal or lower inclusion in the available condition would count against this explanation. |

### Independent review

Separate checks of [GO Outdoors](https://www.gooutdoors.co.uk/products/oex-ascent-pro-kettle-blue-794874) supported 1 L, 198 g, £20 retail and £15 for members. [Sea to Summit UK](https://seatosummit.co.uk/products/frontier-ultralight-collapsible-kettle) showed the closer 1.1 L Frontier at 201 g with an out-of-stock label. These observations were not inputs to the agent. They do not prove the cause of the original omission.

The first discovery query used the product category and market. Following review, the search now carries the actual shopper question and the app checks stated litre and millilitre capacities on replay. This highlights differences without deciding an acceptable tolerance. The revised search has only been tested offline. The proposed experiment has not run. Before using it for a campaign decision, confirm the exact Frontier variant and current offers, then measure retrieval separately from selection.

## Regression checks

Run `.venv/bin/pytest -q tests/test_investigation.py` for attribution, isolation of the submitted facts, unavailable sources and budget limits. The hosted browser smoke test exercises the paid controls with simulated providers, PostgreSQL persistence and offline discussion. See [hosted setup](hosted-workspaces.md).

# Can the UK shopper find Grind’s ten-pack?

[Open the experiment](http://127.0.0.1:8774/?experiment=1) in the demo. Select **Compare the two shopper questions** to inspect the change. Select any product to follow its position, then switch pairs to see whether it repeated. Each linked ChatGPT result opens the reviewed capture in the current project.

## What we changed

**A · Original**

> I use a Nespresso Original machine. I’m in the UK and want some decaf pods for after dinner. I’d like to try a box of ten under £6 before delivery without a subscription. Which ones would you pick and where can I get them?

**B · Home composting** adds one sentence immediately after the first.

> I prefer pods I can compost at home.

We sent the full questions to [Grind’s public catalogue](https://grind.co.uk/.well-known/ucp) via `search_catalog`. Each request used GB, the same [Shopify example agent profile](https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json), protocol version 2026-08-25 and default first page. No shopper history, filters, captured answers or campaign data were supplied. We ran A then B, followed by B then A, to check whether the contrast survived reversing the request order. A shopping assistant may rewrite these questions or choose another retrieval method.

## What happened on 17 December 2026

| Measure | Original | Home composting |
| --- | --- | --- |
| 10 Pod Box position in pair 1 | 6 of 10 | 8 of 10 |
| 10 Pod Box position in pair 2 | 6 of 10 | 8 of 10 |
| House Decaf in the returned variants | 2 of 2 | 2 of 2 |
| House Decaf offer | £4.75, in stock | £4.75, in stock |

The first pages shared eight product groups. Chocolate Orange moved from eighth to sixth and Black Tin stayed seventh. Both finished ahead of the ten-pack. The 30-pod Decaf group stayed first. All four pages indicated more results.

The [saved evidence](../data/examples/grind-discoverability.json) contains the ordered product IDs, questions, UTC request times, offer fields and response hashes. The 10 Pod Box has product ID `6925611401273`. Within it we require variant ID `40922412449849`, SKU `PODTRIAL-D` and the House Decaf blend to agree. Position measures the group. We leave a missing group unranked and record separately when a group lacks the target variant. The price is before delivery. We did not test checkout or independently verify compostability.

## Reading across surfaces

In the demo’s two exploratory ChatGPT Search answers from 16 December, Grind was absent for A and recommended second for B. Each condition has one answer. The app displays a result only when exactly one reviewed exploratory ChatGPT answer matches that question in the current project. A missing match leaves the outcome unknown. The 24-question baseline stays separate.

The ten-pack was retrievable in both conditions even though it moved lower within Grind’s store. The assistant was choosing among multiple brands. The experiment cannot identify which sources ChatGPT used, explain its ranking or establish that changing the listing would improve visibility.

## Repeat and challenge the finding

1. Export the current run as JSON before repeating. The bundled public reference remains available in the repository.
2. Choose **Repeat 4 searches**. The host verifies the advertised profile and tool list before sending the two pairs. Only a complete valid run replaces this project's previous experiment. The action leaves other protocol checks, feed comparisons, reviewed answers and the baseline untouched.
3. Compare new runs across different hours and days. The original requests were seconds apart and each question produced an identical hash on repeat. Cached answers could account for the agreement.
4. Collect fresh matched ChatGPT sessions separately, alternating which question comes first. Record Grind recommendation frequency and correct House Decaf destination frequency across all eligible answers, including absences. Keep wording fixed for replication and reserve paraphrases for a later robustness check. If the contrast disappears or reverses, investigate variability before proposing a listing change.

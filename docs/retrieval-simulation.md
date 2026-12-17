# Replaying the UK ChatGPT shortlists

[Open the local experiment](http://127.0.0.1:8774/?simulation=1) in the Grind demo. Choose a rule to compare cards side by side. Switch to **Retrieval depth** to see how a limit on merchant results affects Grind. Export the table and assumptions as JSON. Reading the replay makes no requests to ChatGPT or a merchant.

## What we can compare

Two signed-out, single-turn ChatGPT Search sessions on 16 December 2026 used the same UK trial-pack request. Only the second question added a home composting preference. The answer cards, first picks and their links were visible. Internal queries, candidate pools, scoring signals and the model version were not visible.

We use display order because both answers contain numbered or ordered product cards. The original answer also had a separate preference list in a different order. The original included five recommended cards. Torrié appeared in a delivery note only. The second answer had three recommended cards and mentioned Dark Decaf on the House Decaf card.

The [matcher](../gtm_lab/plugins/ai_visibility/retrieval.py) requires one current reviewed exploratory ChatGPT Search capture per exact task and at least three consecutive organic ranks. It checks the product name, decaf wording and destination. A shared range URL alone cannot identify a blend. Unresolved recommendations retain their positions and score as misses. A missing or incomplete list withholds the paired result. The replay scores a named recommendation separately from verification of the purchased SKU.

## Candidate evidence

We assembled the [dated UK panel](../data/examples/uk-retrieval-panel.json) after reading the answers. This creates selection bias. We checked merchant listings separately and added alternative candidates. The rules do not read assistant prices, ranks, quotes, reasons or first picks. These are hypotheses about how an assistant might choose from a small set of eligible listings.

| Evidence | How we used it |
| --- | --- |
| [Nespresso Original UK](https://www.nespresso.com/uk/en/order/capsules/original) | Four decaf sleeves including Vaniglia. Verify order minimums before purchase. |
| [Torrié Decaf](https://www.torriecoffee.co.uk/products/decaf-biodegradable-nespresso-pods) and [Grind ten-pack](https://grind.co.uk/products/taster-pack-pods) | Direct brand offers with a home composting claim. The Grind target is House Decaf on the shared page. |
| [Quickvit Eden Project](https://quickvit.co.uk/products/ep-compostable-decaf-caps) and [Destination Mild](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-organic-mild-decaffeinated-destination-p-90768.html) | Retailer offers with a home composting claim. Quickvit's broad Nespresso wording is weaker compatibility evidence. |
| [Lugat Sueno](https://www.maxicoffee.com/en-gb/lugat-nespresso-original-compatible-capsules-sueno-decaf-x-10-p-24901.html) | A less expensive alternative from a retailer. |
| [Cosmai Dek](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-dek-decaffeinato-cosmai-caffe-p-9017.html) and [illy Classico](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-classico-roast-decaf-illy-p-128202.html) | Excluded due to conflicting stock wording for Cosmai and out-of-stock wording without a confirmed price for illy. Later page evidence cannot settle availability during the original session. |
| [Grind letterbox](https://grind.co.uk/products/decaf-nespresso-pods-letterbox-pack) | Excluded by pack size. |

Nine of twelve listings pass the screen for ten pods below £6 before delivery and no reported stock conflict. The panel is restricted to UK decaf products identified as Original-compatible or broadly Nespresso-compatible. One-off purchase, actual stock, compatibility and selected blend still need checking before recommending an offer. Absence of a home claim in this review is unknown evidence. No certification audit was performed.

## Reproduction on the demo pair

Each rule runs unchanged for both prompts. A home claim only takes priority when the preference is present. Sales channel means the machine maker first, then brands selling directly, then retailers. The direct rule groups the maker and direct brands together. Remaining ties use price, then alphabetical product ID. That final arbitrary tie-break matters for Eden Project and Torrié at £4.49 under the price-based rules.

| Rule | Exact top-three positions | Top-three overlap | Exact across both lists |
| --- | ---: | ---: | ---: |
| Home claim then sales channel | 6/6 | 6/6 | 6/8 |
| Home claim then direct | 4/6 | 5/6 | 4/8 |
| Machine maker first | 3/6 | 3/6 | 3/8 |
| Sales channel only | 3/6 | 3/6 | 3/8 |
| Price only | 1/6 | 2/6 | 1/8 |
| Home claim then price | 0/6 | 4/6 | 0/8 |

The first three positions give each answer equal weight. Overlap ignores order within each answer. The wider check uses observed list length. Explicit first picks are scored separately when identified. The best rule put Volluto, Arpeggio and Vienna first, followed by Vaniglia and Torrié instead of Cosmai and illy. With the preference it put Torrié, Grind House Decaf and Eden Project in order. All candidates are ranked before scoring, so we do not predict when the assistant stops listing products.

## How much of the catalogue would the assistant need?

We use the [twelve captured searches](shopper-intent.md) from 17 December or the most recent complete project run. Hold the home claim and sales channel rule fixed. Only Grind faces the extra requirement that its product group be within the chosen depth, with House Decaf in stock, a qualifying price and no explicit subscription requirement. The other merchants lack equivalent probes. The panel price stays frozen. This is a sensitivity check for one merchant.

- At three results only the broad capsule pair matches both top threes. Both queries omit decaf, so the exact variant check is essential.
- At five results all five shorter pairs succeed. The full question misses the group and scores four of six.
- At ten results all six pairs succeed. The two answers cannot distinguish those retrieval paths.

## Prospective testing

The [first validation wave](simulation-validation.md) froze the panel, rule definitions and primary score before collecting four new answers. For the next wave, extend candidate discovery. Include previously unseen paraphrases and another eligible direct home-compostable product. Vary one preference at a time and repeat across days. Report unsupported products, missed positions and agreement by question. A pilot that selected its candidates and rules after seeing the answers cannot estimate future accuracy or establish whether ChatGPT used UCP.

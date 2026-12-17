# Which checks add useful competitors first?

[Compare batches](http://127.0.0.1:8774/?evaluation=verification) · [Initial study](cross-retailer-discovery.md) · [Frozen protocol](../evaluations/verification-protocol.md) · [Follow-up record](../evaluations/followup.json)

On 17 December 2026 the agent took Grind’s UK comparison from six to fifteen verified offers. Eight came from previously unread MaxiCoffee UK pages. A ninth came from matching the Waitrose CRU Kafe barcode to its manufacturer's ten-pack. All 23 candidates now have an inspection. Eight still need evidence. Thirteen verified offers depend on MaxiCoffee UK and none of the nine additions has a documented home compostability claim in the checked fields.

## Priority experiment

The [live skill](../gtm_lab/plugins/ai_visibility/retail/VERIFICATION.md) asks the analyst to choose short listing IDs and compatibility checks in three batches. Software limits the counts and the available routes. Only the first batch is chosen without feedback. Each subsequent request receives the previous results. The model used four requests, including its final nominations. Its stated objectives favoured Waitrose and brand evidence first, then inexpensive specialist packs. In practice the order matched the input exactly. The observed sequence gives no evidence that feedback improved its choices.

| Cumulative checks | Live choices | Original queue replay | Guided replay |
| --- | ---: | ---: | ---: |
| 4 listings and 2 compatibility checks | 2 | 2 | 4 |
| 8 listings and 4 compatibility checks | 6 | 6 | 7 |
| 11 listings and 5 compatibility checks | 9 | 9 | 9 |

Cells count additional offers passing the same checks. The live agent nominated all nine, with zero unsupported nominations under the verifier. Agreement with a verifier visible to the agent cannot establish independent precision. The retained Nescafé offer arrived in batch three. The previously absent MaxiCoffee Lavazza ten-pack stayed outside the closed queue.

After this result I added optional guidance for future runs. The rule favours an explicit Original line and matching pack count, then home wording, individual machine and size cues, and lower price. It reserves a slot for a seller with fewer supported offers and prefers manufacturer evidence for compatibility. The supply counts update from the observations released so far. The replay reached Nescafé in batch two. The [scorer](../evaluations/verification.py) supplies saved outcomes only after each choice. The rule was designed with knowledge of this sample. A new blind comparison with shuffled queue order would test whether the gain transfers.

## Missing machine evidence

The five secondary routes were researched in advance and tied to the existing barcodes. The model chose their order. The [adapters](../gtm_lab/plugins/ai_visibility/retail/compatibility.py) check specific source layouts. A changed or missing identifier requires review. Overseas pages provide product guidance only. All commercial and environmental claims belong to the UK listing.

| Offer | Decision and source |
| --- | --- |
| CRU Kafe Organic Decaf | [CRU Kafe](https://www.crukafe.com/collections/all/products/decaf) matches GTIN 5060399772518 on the ten-pack and confirms Original. Keep the Waitrose price of £4.95. |
| CafePod Decaf Brunch Blend | [CafePod](https://www.cafepod.com/products/decaf-brunch-blend-nespresso-compatible-coffee-pods) matches the code but excludes Maestria. Ask for the machine model. |
| illy Decaf Espresso | [La Bottega del Caffè](https://labottega-delcaffe.ch/en/products/illy-decaffeinato-nespresso-kompatible-kapseln-10-stk) matches the Waitrose code and reports exceptions for certain U, Umilk, Expert and Prodigio models bought after 25 July 2016. Confirm the model and date. The other illy barcode stays separate. |
| L’OR Ristretto | [Viking Ireland](https://www.vikingdirect.ie/en/l-or-espresso-decaffeinato-ristretto-coffee-nespresso-capsules-pack-of-10-p-3697480) matches the code but gives range-level guidance. Seek a variant-specific statement. |
| Caffè Nero | [The UK shop](https://www.caffenero.com/uk/shop/decaffeinated-coffee-capsules) did not establish the same retail barcode. The words “Original Blend” describe the blend. |

## Unread listings in live order

| UK product page | Price before delivery or outstanding evidence |
| --- | --- |
| [No.1 Peru Decaf Coffee Capsules](https://www.waitrose.com/ecom/products/no1-peru-decaf-coffee-capsules/985587-848521-848522) | Missing or inconsistent pack count · Original line unconfirmed |
| [Starbucks Blonde Espresso Roast Decaf](https://www.waitrose.com/ecom/products/starbucks-blonde-espresso-roast-decaf/473883-823034-823035) | Price conflict |
| [Little's Decaf Rich Hazelnut Coffee Capsules](https://www.waitrose.com/ecom/products/littles-decaf-rich-hazelnut-coffee-capsules/952625-1-2) | Missing or inconsistent pack count · Original line unconfirmed |
| [10 Nespresso* Original Compatible Capsules Smooth Decaf – GIMOKA](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-smooth-decaf-gimoka-p-117656.html) | £1.40 |
| [10 Nespresso* Original Compatible Capsules Espresso Decaffeinato – CAFE ROYAL](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-espresso-decaffeinato-cafe-royal-p-88800.html) | £2.60 |
| [10 Nespresso* Original Compatible Capsules Espresso Barista Decaffeinated – KIMBO](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-espresso-barista-decaffeinated-kimbo-p-156891.html) | £2.60 |
| [10 Nespresso* Original Compatible Capsules Dek Decaffeinato - COSMAI CAFFÉ](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-dek-decaffeinato-cosmai-caffe-p-9017.html) | £2.90 |
| [10 Nespresso* Original Compatible Capsules Decaffeinato – BONINI](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-decaffeinato-bonini-p-14719.html) | £1.55 |
| [10 Nespresso* Original Compatible Capsules Deca – CAFFE MAURO](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-deca-caffe-mauro-p-188427.html) | £2.90 |
| [10 Nespresso* Original Compatible Capsules Colombia Origins Decaf – NESCAFE FARMERS](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-colombia-origins-decaf-nescafe-farmers-p-122054.html) | £2.90 |
| [10 Nespresso* Original Compatible Capsules Blue Leggerezza Decaf – MISCELA D'ORO](https://www.maxicoffee.com/en-gb/10-nespresso-original-compatible-capsules-blue-leggerezza-decaf-miscela-doro-p-110491.html) | £3.90 |

Both Starbucks prices remain on hold, including the original Espresso record. This test did not investigate delivery, personalised prices or AI recommendation frequency. The previous shortlist was carried forward without refreshing the six prices. It remains a dated research sample.

## Reproduce and extend

Run `.venv/bin/python -m evaluations.verification` and `.venv/bin/pytest -q tests/test_verification.py` offline. The evaluator checks hashes of both records, validates each batch and recomputes the comparison. HTML is not stored. The [tests](../tests/test_verification.py) cover source substitutions, negation, exceptions, ambiguous barcodes, a stale parent, partial failure, budget exhaustion and an offline model making unsupported choices. An extra guard for exceptions after an affirmative sentence was tested offline after the run.

For a separately approved live study, use `.venv/bin/python -m gtm_lab.plugins.ai_visibility.retail.verification --from-run PATH --output NEW_PATH --allow-paid` with a trusted local cross-retailer output. The session uses a 24-hour evidence window, a conservative study choice. It reads at most eleven new listings and five approved secondary pages. The five registered routes cover this case only. New unknown barcodes need a reviewed route. No follow-up writes to a campaign, modifies the earlier study or counts as a consumer observation.

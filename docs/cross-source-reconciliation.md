# Cross-source reconciliation for Grind UK

[Open the comparison](http://127.0.0.1:8774/?evaluation=reconciliation) · [Verification study](adaptive-verification.md) · [Source discovery](autonomous-evidence-discovery.md)

**Manufacturer guidance adds one supported offer.** The same barcode at a second shop adds evidence about product identity. A second purchase option still needs its own suitable price, stock and machine evidence.

## Follow the evidence

The study reuses the 23 UK listings and five secondary checks from the verification study. One additional listing comes from the later Mocafino microdata extraction. The original diagnostic and its re-extraction share a URL and content digest, so they count once. The remaining discovery leads lack an exact identifier or a readable product. They stay in the source discovery study for further review.

| Evidence available | Supported offers | What changes |
| --- | ---: | --- |
| Only seller listings | 14 | CRU Kafe has no unconditional Original statement on the Waitrose listing. |
| Listings and secondary checks | 15 | CRU Kafe’s own statement matches the ten-pack barcode. The Waitrose price remains £4.95. |
| All sources except MaxiCoffee | 2 | Waitrose retains CRU Kafe and Lavazza. The saved Mocafino listing cannot replace MaxiCoffee’s Kimbo offer. |

These counts describe seller offers in a fixed sample. There were four holds for missing evidence, two listings that require a shopper question, two price conflicts and one unavailable offer. None of the counts measures market share or assistant recommendation frequency.

## Rules and examples

- **Product identity.** Check the GTIN checksum, normalise leading zeros and require the same brand and single ten-pack for cross-seller links. The two illy codes stay separate. Missing identifiers allow a standalone decision only. A conflicting brand or known pack size blocks the join and flags the affected offers. Repeated URLs are rejected and identical content hashes cannot supply another seller match.
- **Offer terms.** MaxiCoffee recorded £2.60 and stock for Kimbo. Mocafino recorded £2.87 and an out-of-stock structured offer. The two prices describe different sellers. The two Starbucks listings each contain an internal price conflict, so the output withholds their prices.
- **Compatibility.** Only a fresh, approved brand claim bound to the exact pack can close a missing Original check. A different seller cannot confer that status. CafePod needs a machine check for Maestria. Waitrose illy needs the model and purchase date. L’OR has range-level evidence. Caffè Nero lacks a confirmed source barcode.
- **Home compostability.** Only explicit local evidence counts. Destination has a documented claim. Missing claims remain unknown. No inference follows from a generic compostability statement.
- **Time.** The replay uses the verification run’s finish time on 17 December 2026 and the existing 24-hour evidence window. Run finish times approximate individual reads. The later diagnostic has no precise capture time and can corroborate identity only. Its historical stock flag does not establish current availability. Recheck price and fulfilment before making a purchase recommendation.

The [engine](../gtm_lab/plugins/ai_visibility/retail/reconciliation.py) accepts trusted, normalised observations from one UK pod study. It retains the source of each compatibility decision, seller terms, linked listings and outstanding issues. The [snapshot adapter](../gtm_lab/plugins/ai_visibility/retail/reconciliation_study.py) checks the saved input hashes. A product can have several seller records. The module accepts one observation per URL and uses the existing registered compatibility routes. It does not resolve seller ownership, compare multiple time series or approve unfamiliar manufacturers automatically.

## Agent evaluation

The [skill](../gtm_lab/plugins/ai_visibility/retail/RECONCILIATION.md), [tool](../gtm_lab/plugins/ai_visibility/retail/reconciliation_agent.py) and [expected answers](../evaluations/reconciliation-reference.json) were committed before the run in `cf58e8e`. Each reference row specifies action, local pence or null, documented home claim, machine evidence IDs and other seller IDs, in that order. The model receives the public brief and short IDs. It can call only `inspect_evidence`, which returns original structured fields, including existing source checks, without the answer key or final decisions. The model proposes answers. The application calculates eligibility independently.

The [saved run](../evaluations/reconciliation_run.json) used two personal model requests, one evidence read and no web requests. It agreed on all five fields for all eleven selected listings. These cases were chosen from known evidence, with expectations authored for this study. They include both sides of one matched product. The score measures following the rules on supplied facts. It cannot establish general accuracy, independent discovery ability or extraction quality. Both removal scenarios are offline replays.

The module is a read-only research tool isolated from campaign chat, memory and shopper observations. New projects do not inherit this sample. No model call occurs when opening the dashboard.

## Replay offline

```sh
.venv/bin/python -m evaluations.reconciliation
.venv/bin/pytest -q tests/test_reconciliation.py
make build
```

The [scorer](../evaluations/reconciliation.py) checks sealed records, evidence handles, skill digest and request count, then reports differences by field. The [tests](../tests/test_reconciliation.py) cover mismatched variants, stale and conflicting sources, duplicate evidence, seller-specific prices, conditional claims and unsupported agent proposals. The strongest next test is an unfamiliar retailer and product family with separately reviewed labels.

# Merchant readiness

Open [Merchant readiness](http://127.0.0.1:8774/?merchant=1) in an active UK Grind decaf pods project. Ask **“Compare Grind and Torrié structured data, variant URLs and merchant feeds.”** The read-only `inspect_merchant_readiness` tool and the workspace share the same comparison. The agent uses the dated reference until an operator chooses **Check 3 pages**. No model call or merchant login is needed.

## Read the three pages

The [reference](../data/examples/uk-merchant-pages.json) records the public HTML observed on 17 December 2026. The [connector](../gtm_lab/plugins/ai_visibility/merchant_pages.py) matches the target brand, SKU, product type, blend, pack evidence and destination. It checks the product's own offer. Torrié's pack count must come from that product's markup or from the storefront record with the same SKU, slug and name. The checker assembles the bounded storefront stream and respects both byte-length and newline row boundaries before reading product records. Earlier project scans require a fresh Torrié check. The connector reads canonical, UCP and buy links without following them. All three inputs are fixed, HTTPS only, size and time limited, with redirects disabled. A change to an identifier or a different page layout requires review.

| Page | Product data | What to investigate |
| --- | --- | --- |
| [Grind shared taster pack](https://grind.co.uk/products/taster-pack-pods) | ProductGroup with 21 variants. House Decaf is PODTRIAL-D, £4.75, marked in stock. | The buy link selects regular House, PODTRIAL-H. The group contains the decaf offer even when it is not selected. |
| [Grind House Decaf](https://grind.co.uk/products/taster-pack-pods?variant=40922412449849) | The same decaf offer and group canonical. The buy link now targets PODTRIAL-D. | Check the displayed selection in fresh sessions. A common canonical alone is insufficient reason to change the site. |
| [Torrié Decaf](https://www.torriecoffee.co.uk/products/decaf-biodegradable-nespresso-pods) | Standalone Product, WKB-250767, £4.49, marked in stock. | A leading apostrophe makes the GTIN field unusable as received. Ask for the authoritative identifier before matching. |

**Browser observation, 17 December 2026.** In one in-app browser session the shared URL and then the variant URL both displayed House beside the intensity after loading. The second URL retained the decaf selector. This conflicts with its HTML buy target. No blend was clicked and no basket was tested. Repeat in separate sessions with the order reversed before acting. Use **Record a browser check** to save a new pair. A page scan clears the previous pair.

Grind's target variant has no observed GTIN in the inspected JSON-LD. It advertises a UCP relation. A missing relation on Torrié's page leaves protocol support unknown. These observations cannot establish real stock, checkout behaviour, which catalogue an assistant read or what caused a ranking. Compare the [Google guidance for variants](https://developers.google.com/search/docs/appearance/structured-data/product-variants) and [merchant product data specification](https://support.google.com/merchants/answer/7052112?hl=en) for background. This is a focused consistency check, not a platform certification.

## Compare a merchant export

Choose **Compare export** under the relevant brand. Supply an authorised UTF-8 CSV or TSV extract of up to 5,000 rows and 1 MB. For example, these synthetic rows demonstrate the input format. They do not describe either merchant's actual submission.

```csv
id,title,link,price,availability,brand,sku,item_group_id,gtin
example-1,Grind House Decaf 10 pods,https://grind.co.uk/products/taster-pack-pods,4.75 GBP,in_stock,Grind,PODTRIAL-D,example-group,
example-2,Torrié Decaf 10 pods,https://www.torriecoffee.co.uk/products/decaf-biodegradable-nespresso-pods,4.49 GBP,in_stock,Torrié,WKB-250767,,
```

- Required columns are `id`, `title`, `link`, `price` and `availability`. Optional columns are `brand`, `sku`, `item_group_id`, `gtin` and `multipack`. Preserve GTIN leading zeros. Use the UK one-off price before delivery.
- The [checker](../gtm_lab/plugins/ai_visibility/merchant.py) requires one candidate by SKU, exact URL or House Decaf title on the shared page. A duplicate target ID or ambiguous rows stop the import. Fields that contradict the product are flagged. A merchant item ID can differ from a SKU. Feed group ID presence is checked separately because merchant and storefront identifiers can differ. Price and stock come from the checked feed destination. If that page could not be read, the comparison reports unknowns. The checker flags bundles such as 2 × 10 pods and two 10-pod boxes by checking the box count separately from the pods per box. Saved comparisons made with an earlier pack check require reimport.
- The example Grind row should flag a shared link. Change only the link to the House Decaf URL in a local copy and compare again. The warning should disappear. Missing identifier evidence remains unresolved. This checks the parser, not assistant performance.
- CSV data goes to the loopback server. It saves only the latest findings, import time, line number, page check time and file hash per project, campaign and brand. Imported URLs are never fetched. A live model turn can receive the resulting report. Clearing results does not remove earlier chat reports.
- A successful refresh marks previous feed comparisons for reimport. Partial scans display unknowns. A completely failed check retains prior evidence. Stale writes return a conflict. The catalogue, saved answers and baseline counts stay intact.

## From evidence to a test

When a reviewed answer recommends the matching House Decaf SKU but links to the shared page, the existing [hypothesis tool](competitor-intelligence.md) includes the latest purchase-link comparison. First measure which blend the shopper sees on arrival. If a real export already points to the right URL, investigate how the platform chooses its cited destination before editing a feed. Test a feed change only after merchant approval and confirmed platform ingestion. Keep prompts, controls and measurements separate from the local CSV comparison.

Automated checks cover product identity, rejected destinations, stale exports, project isolation, chat routing and unchanged response evidence in [parser tests](../tests/test_merchant.py) and [workspace tests](../tests/test_workspace.py).

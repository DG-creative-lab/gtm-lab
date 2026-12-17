# Product matching for Grind decaf pods

[Compare listings locally](http://127.0.0.1:8774/?products=1) · [Reviewed sources](../data/examples/grind-uk-sources.json) · [Resolver](../gtm_lab/plugins/ai_visibility/identity.py) · [Tests](../tests/test_product_identity.py)

## What the lead can conclude

Evidence reviewed on 16 December 2026 for the UK Grind decaf pod family.

| Comparison | Decision | Evidence |
| --- | --- | --- |
| [Waitrose](https://www.waitrose.com/ecom/products/grind-compostable-house-blend-decaf-coffee-pods/660251-803352-803353) and [Ocado](https://www.ocado.com/products/grind-pod-refills-decaf-blend/591679011) | Possible match | Both list ten pods. Waitrose identifies House Blend Decaf. Ocado compares the flavour to House and gives intensity 8. Neither cue establishes its variant. The automated check returned HTTP 403. Its GTIN remains unknown. |
| Waitrose and [Peeko](https://peeko.co.uk/products/10-pack-grind-coffee-pods-decaf) | Same retail item | Both name the ten-pod House decaf pack and list GTIN `5060574950212`. Waitrose records the code under `props.pageProps.product.barCodes` for item `660251-803352-803353`. Peeko records it on the single variant of the matching Shopify product. The sold-out notice at Peeko affects purchase availability. |
| [Grind letterbox](https://grind.co.uk/products/decaf-nespresso-pods-letterbox-pack), House versus Dark | Different retail items | Both contain 30 pods. The selected blends differ. Each has a separate seller SKU. |
| Grind letterbox versus [bulk](https://grind.co.uk/products/decaf-nespresso-pods-bulk), both House | Different retail items | The same blend appears in thirty- and hundred-pod boxes. Count them separately for purchase decisions. |

The next check for Ocado is a barcode on the actual ten-pack, a product-specific merchant record or a manufacturer mapping tied to the retailer item. In **Review listing**, record only values established for that product. Save the source note and compare again. Keep the field blank while uncertain.

## How it works

1. Start with the campaign family. The current resolver covers UK Grind decaf pods. Only reviewed brand and retail pages participate. A new link, editorial review or excluded item cannot establish identity.
2. Split a multi-option page into a record per blend. A local SKU identifies an option within a seller. Every option retains its seller, original source link and dated review. The count applies to the whole page. Use separate variant URLs for separate counts.
3. Validate the [GS1 check digit](https://ref.gs1.org/standards/genspecs/15.0.0/#page=465) and compare valid GTIN-8, GTIN-12, GTIN-13 and GTIN-14 strings using [14-digit normalisation](https://support.gs1.org/support/solutions/articles/43000734355-what-is-the-required-format-of-gtin-in-gs1-edi-standards-). A valid checksum alone cannot prove assignment. Automated reads can flag contradictory evidence. Only reviewed codes determine a positive match.
4. Quarantine a shared code when known pack counts or named blends conflict anywhere in that group. A generic listing cannot bridge incompatible variants. Different reviewed codes, blends or counts keep records separate. Missing evidence leaves a possible match unresolved.
5. Matching reviewed codes with matching known counts and no contradiction share a product key. Prices, seller SKUs and delivery conditions remain separate. A match does not establish a current purchase route or an AI endorsement.

Try asking **“Are the Waitrose and Ocado listings the same product?”** The agent's `resolve_products` tool and the comparison view use the same decision rules. If several variants fit the question, select the pair in the view. This module provides identity evidence for later attribution. Existing capture totals, seller offers and earlier chat results remain unchanged.

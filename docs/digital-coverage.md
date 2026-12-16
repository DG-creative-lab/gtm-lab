# UK product discovery and verification

**Decision for the lead** — Which exact products can a UK shopper find, which sources describe them, and which facts should we verify before measuring recommendations?

## Run the exercise

1. Start from the [UK decaf campaign](http://127.0.0.1:8774/?plan=grind) and approve its scope, or [inspect the bundled project](http://127.0.0.1:8774/?discovery=1). The bundled ten-pack study marks larger boxes as context.
2. Open **Digital coverage**. The [eight dated reference pages](../data/examples/grind-uk-sources.json) appear only for matching UK Grind decaf pod briefs. They are research observations and can include cached content. The number of pages differs from the number of sellers.
3. **Check public pages** reads the [Grind decaf collection](https://grind.co.uk/collections/decaf) and [All Decaf directory](https://alldecaf.co.uk/supermarket-pods/grind/). The connector extracts candidate pod links, checks up to twelve direct or editorial pages on configured domains and records failures. It sends no campaign text, location details or account credentials. Community pages require manual review.
4. **Find & add sources** offers four searches. Open a query yourself or import public HTTPS links from an [organic results file](https://serpapi.com/organic-results). The UK connector can also submit one selected query to the [SerpApi Google endpoint](https://serpapi.com/search-api) with your key. This consumes search quota. No scheduled searches or automatic retries. The host keeps up to ten distinct candidate links per request and never fetches arbitrary search results. The project holds up to 50 pages.
5. Open the original page before **Review**. Check country, format, blend, count, exact seller, price, subscription terms, waste claims and order control. Record concise evidence. Mark beans, instant coffee or caffeinated variants as a different product. Record editorial and community mentions separately. Avoid usernames and personal details. Export the register using the download button.
6. **Ask the agent** prepares a question. The offline route works without a key. Optional live model turns can send the evidence notes and URLs to the selected model provider. Verify the answer against the linked claims.

7. Choose **Compare products** to [resolve the retail item](product-identity.md). Confirm blend, pack size and barcode against each source. For seller pages with multiple blends, enter a separate identifier for each.

## Agent capabilities

| Tool | Skill and output | Boundary |
| --- | --- | --- |
| `discover_sources` | [Source discovery](../gtm_lab/plugins/ai_visibility/skills/source_discovery/SKILL.md) prepares scoped search queries and lists the origins of saved links. | Only an explicit workspace action runs a network request. |
| `verify_coverage` | [Source verification](../gtm_lab/plugins/ai_visibility/skills/source_verification/SKILL.md) separates dated findings, unavailable pages, candidate offers and discussion. | A failed refresh preserves earlier evidence and flags manual review. A user review can correct or exclude it. |
| `resolve_products` | [Product identity](../gtm_lab/plugins/ai_visibility/skills/product_identity/SKILL.md) compares two seller variants and explains the verdict. | Comparison leaves the original offers intact. |
| `plan_campaign` | [Campaign planning](../gtm_lab/plugins/ai_visibility/skills/campaign_planning/SKILL.md) asks for corroboration before fitting a test. | Promotion into a scored study still requires an explicit campaign revision. |

[Page checks](../gtm_lab/plugins/ai_visibility/uk_scan.py) record a timestamp, a digest of normalised text, controlled signals and selected GBP product offers from structured markup. A marker anywhere on the page can belong to another variant. Check discrepancies using the selected variant and seller. A SKU is local to a merchant. Cross-seller identity needs stronger support such as a matching barcode. An order option establishes neither current inventory nor delivery to a specific address.

## First scan · 16 December 2026

[Download the actual register](../data/pilots/grind-uk-coverage-v1.json). The two indexes yielded four candidate links. Three were already known. Seven page checks succeeded and Ocado denied automated access. The public forum was reviewed separately. No account, payment or checkout was involved.

| Evidence | Follow-up |
| --- | --- |
| [Grind 30](https://grind.co.uk/products/decaf-nespresso-pods-letterbox-pack), [60](https://grind.co.uk/products/refills-of-compostable-coffee-pods-60-pod) and [100](https://grind.co.uk/products/decaf-nespresso-pods-bulk) have separate House and Dark offer identifiers in product markup. The 60-pod link was newly discovered. | Check the selected purchase option. Page-wide availability wording is mixed. Keep these boxes separate from single ten-packs. |
| [Waitrose](https://www.waitrose.com/ecom/products/grind-compostable-house-blend-decaf-coffee-pods/660251-803352-803353) names House Blend. [Ocado](https://www.ocado.com/products/grind-pod-refills-decaf-blend/591679011) uses the broader Decaf Blend title. | Waitrose and Peeko share a reviewed barcode. Check Ocado manually before grouping its offer with them. |
| [Peeko](https://peeko.co.uk/products/10-pack-grind-coffee-pods-decaf) displayed a sold-out message. [Trolley](https://www.trolley.co.uk/product/grind-pod-refills-decaf-blend/KYE927) references a retailer. | Neither supplies an additional confirmed purchasing route. |
| [Balance Journal](https://www.balancejournal.co/food-drink/best-decaf-coffee-pods) covers House Decaf. A [public UK thread](https://www.reddit.com/r/ADHDUK/comments/1r5ihcx/decaf_or_lowcaf_coffee_recommendations/) mentions the pods without an exact pack. | Record discussion. Check affiliate incentives and avoid generalising sentiment from one thread. |

This is a bounded sample. It cannot measure distribution share, explain an assistant’s retrieval process or establish that changing a listing would help. Next, compare which verified sources and variants appear in reviewed AI answers for matched UK shopping tasks.

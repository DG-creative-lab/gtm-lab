# What can a shopping agent retrieve from Grind?

Open [Commerce protocols](http://127.0.0.1:8774/?protocols=1) in the UK Grind decaf pods project. The [reference run](../data/examples/grind-ucp.json) works offline. Ask **“Compare Grind’s UCP response with the website for House Decaf.”** The agent loads the commerce protocols skill and the read-only `inspect_commerce_protocols` tool. It can explain the recorded evidence and propose a test.

## What the four checks showed

On 17 December 2026 we read [Grind’s public profile](https://grind.co.uk/.well-known/ucp). It advertised catalogue search, lookup and Shopify’s catalogue extension over the Model Context Protocol (MCP). We used the [Shopify example agent profile](https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json), protocol version 2026-08-25 and country GB. We repeated the checks through GTM Lab’s connector. The results below are observations of this configuration.

| Question | Request | Observed result |
| --- | --- | --- |
| Can a shopper discover the ten-pack? | Search for “decaf coffee pods” | The 10 Pod Box was the ninth product on a first page of ten. More products were available. The group advertised 21 blend options and returned ten variant records including House Decaf. |
| What happens without a blend? | Request product 6925611401273 | Regular House, PODTRIAL-H |
| Can an agent choose decaf by name? | Same product, select Blend = House Decaf | House Decaf, PODTRIAL-D. The selling plan flag was false. |
| Can an agent retrieve a known variant? | Look up variant 40922412449849 | Exact input match for House Decaf. This check starts with the ID and cannot measure discoverability. |

The selected offer agreed with the [website evidence](merchant-readiness.md) on SKU, £4.75 price and advertised availability. The description mentioned home composting and Original-style Nespresso compatibility. Decaf appeared in the blend name and option. There was no observed GTIN. A checkout link was present. Its value was discarded.

## Where the paths diverge

Grind’s selected catalogue result included the [shared product URL](https://grind.co.uk/products/taster-pack-pods) and no variant storefront URL. The site’s JSON-LD included the [House Decaf offer URL](https://grind.co.uk/products/taster-pack-pods?variant=40922412449849). A previous browser check saw regular House on both destinations in one session. A shared canonical, an HTML purchase link, a rendered selection and a catalogue record are separate observations.

First reproduce the landing in independent browser sessions, reverse the visit order and check the selected blend before interacting. If selection fails, inspect how the storefront initialises the blend. If it works consistently, measure which links assistants cite under matched prompts. Keep that experiment separate from catalogue availability. There is no evidence here that ChatGPT used UCP or that the search position determines an AI recommendation.

## Repeat and review

Choose **Check Grind catalogue** to replace only this project’s protocol check. The public calls send the test profile, fixed identifiers or query, and GB country context. They never include a brief, consumer answer, local feed, shopper account or model key. Export the evidence JSON before refreshing to retain a comparison copy. The source date for the website and the browser observation are displayed separately.

The [connector](../gtm_lab/plugins/ai_visibility/ucp.py) validates a pinned endpoint and version, lists tools and accepts only search, lookup and product detail. It follows no redirects or merchant-provided URLs. Unavailable tools, unsupported replies, partial search pages and identity conflicts remain explicit. A failed discovery or complete request failure leaves earlier evidence in place. A successful partial check shows gaps for the unavailable calls. Unknown fields, merchant instructions, descriptions, checkout URLs and raw responses stay out of the saved report. Response hashes identify the JSON payloads used.

[Shopify’s Storefront Catalog documentation](https://shopify.dev/docs/agents/catalog/storefront-catalog) describes the agent profile and request format. Different agents may negotiate different tools. This pilot covers one merchant, one country and one profile. See the [protocol tests](../tests/test_ucp.py) and [workspace tests](../tests/test_workspace.py) for the offline safety and evidence checks.

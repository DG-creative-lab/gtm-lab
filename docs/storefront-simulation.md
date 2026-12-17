# Which blend opens from a Decaf recommendation?

[Open the simulation](http://127.0.0.1:8774/?evaluation=storefront) · [Review the separate live experiment](controlled-experiments.md)

## Try a single change

Start with **Decaf link**, **House** saved and **Saved blend first**. The shopper sees regular House. The HTML buy target and structured offer both identify House Decaf. Switch only the selection rule to **Link first**. The displayed blend changes to House Decaf.

Next, open **Product data** and remove the structured offer. The simulated shopper still sees House Decaf, but the merchant parser can no longer verify the Decaf offer. Fixing the buy target to House creates a separate disagreement. Use **Reset** to return to the original combination.

These are consequences of explicit assumptions. The original live check returned HTTP 429 on every assigned visit. It supplied no blend measurements to calibrate these rules.

## What we held fixed

The [catalogue](../data/examples/grind-ucp.json) identifies House as PODTRIAL-H and House Decaf as PODTRIAL-D. The [product page reference](../data/examples/uk-merchant-pages.json) contains the shared page, the Decaf selector, different HTML buy targets and the ten-pack group. The fixture holds price at £4.75, availability at in stock and copy constant. It models two of the 21 variants. The linked product data is dated 17 December 2026.

The full set contains 72 combinations. Each one gets an isolated browser context with a deliberately seeded preference. A visit does not imply a preference was saved.

| Variable | Values |
| --- | --- |
| Incoming destination | Shared ten-pack, explicit Decaf selector |
| Saved blend | None, House, House Decaf |
| Selection rule | Always House, saved blend first, link first |
| HTML buy link | Follow incoming destination, always target House |
| Structured data | Decaf offer included, Decaf offer omitted |

Each preference receives equal weight for comparison. With the explicit Decaf link and intact product data the following outcomes distinguish the rules.

| Rule | No preference | House saved | Decaf saved |
| --- | --- | --- | --- |
| Always House | House | House | House |
| Saved blend first | Decaf | House | Decaf |
| Link first | Decaf | Decaf | Decaf |

A shared link has no explicit variant. Both preference-aware rules use the saved choice when available and otherwise display House. Changing the HTML buy relation or JSON-LD alone cannot change selection in this fixture because the selection script never reads those fields. Other storefront implementations could couple them.

## How the checks work

The [Python model](../gtm_lab/plugins/ai_visibility/experiments/storefront.py) generates assignments and expected outcomes. A [separate JavaScript fixture](../frontend/storefront.mjs) reads the query string and local storage, updates the visible label and button, and supplies the synthetic HTML. Playwright serves each document in memory on a reserved invalid domain. It blocks other requests. The merchant URLs appear only as inert product identity fields.

The [browser check](../evaluations/storefront.py) uses the same visible-blend reader and merchant parser as the live test. Each synchronous local render is sampled twice, 100 ms apart. Both samples must match. This short interval is suitable for static fixtures only. All 72 checks must pass before the saved matrix is replaced. The digest covers the model and browser scripts. The interactive page replays the checked combinations. It does not open a merchant page.

From Merchant readiness, select **Ask the agent about the rules**, or ask **“Simulate the storefront. Can a saved House preference override a Decaf link?”** The read-only `simulate_storefront` tool checks the saved matrix against the current model. It does not refresh a merchant, change an observation, reprioritise campaign hypotheses or count synthetic visits as shopper responses.

## Reproduce and challenge the model

Use the browser setup in [controlled experiments](controlled-experiments.md). Run these commands from the repository root.

```sh
make storefront
.venv/bin/pytest -q tests/test_storefront.py tests/test_workspace.py -k storefront
make check
```

The checks establish agreement between implementations. To distinguish explanations in a merchant-approved environment, repeat the Decaf link with no saved blend and then with House deliberately saved. A change from Decaf to House favours the saved-preference explanation. House both times calls for investigating selector handling. Decaf both times weakens both failure explanations. Include a regular House link with Decaf saved as a safeguard. Record ambiguous outcomes separately and verify the actual purchase destination before considering any intervention. No AI visibility, sales or checkout effect is estimated here.

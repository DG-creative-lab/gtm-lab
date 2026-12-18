# Does the Grind link open House Decaf?

[Review the saved experiment](http://127.0.0.1:8774/?evaluation=landing) · [Open Merchant readiness](http://127.0.0.1:8774/?merchant=1)

## First run · 17 December 2026

**Inconclusive.** The [shared ten-pack](https://grind.co.uk/products/taster-pack-pods) and [House Decaf selector](https://grind.co.uk/products/taster-pack-pods?variant=40922412449849) returned HTTP 429 on all eight controlled navigations. There were zero readable selections. The earlier same-session observation motivated the experiment. It remains separate, as does the successful shared-page visit used to locate the two blend indicators before the plan was frozen.

| Visit | Shared URL | Selector URL |
| --- | --- | --- |
| First visit in a fresh context | 2 assigned, 2 unknown | 2 assigned, 2 unknown |
| Second visit in the same tab | 2 assigned, 2 unknown | 2 assigned, 2 unknown |

We cannot tell whether the variant link works, whether session history matters or why the store limited access. Keep the current destination. Check access with the merchant before collecting again. An approved test storefront would let the team isolate variant selection without sending traffic to the public store.

The [protocol](../evaluations/landing_protocol.md), driver and scorer were committed in `6ebb9f2` before the run. The [trace](../evaluations/landing_run.json) retains all assignments. [Offline replay](../evaluations/landing.py) verifies the capture digest and original protocol fingerprint. The digest detects changed files. It cannot authenticate a new observation.

## What the module tests

[The first ranked hypothesis](hypothesis-prioritisation.md) concerns the destination after a recommendation. In each of four new desktop Chromium contexts the browser opens both URLs. The order is shared first, selector first, selector first, shared first. Only the first navigation contributes to the primary comparison. Cookies and local storage can carry over to the second navigation. The repeated visits are dependent observations.

The [browser driver](../frontend/landing.mjs) reads the visible blend label and selected button before interaction. The [validator](../gtm_lab/plugins/ai_visibility/experiments/landing.py) checks both samples, timing, assignment, retained URL, ten-pack copy markers, product group, SKU, price and stock. The HTML buy link is reported separately. A missing, changing or conflicting selection stays unknown. A failure on the first visit invalidates its paired repeat. No blend, buy link, consent control or basket is clicked.

| Observations | Next action |
| --- | --- |
| Any fresh visit unknown | Resolve the evidence gap before drawing a conclusion. |
| Mixed fresh outcomes | Investigate variability and timing. |
| Both fresh selector visits show regular House | Inspect storefront selection. |
| Fresh selector succeeds consistently, repeats incomplete or different | Resolve missing evidence or investigate session persistence. |
| Both arms consistently show House Decaf | Lower the priority of landing checks. |
| Only the selector consistently shows House Decaf | Inspect the actual submitted destination and replicate across devices. |

Only the last two cases lower the priority of this project’s matching landing test. Any access restriction pauses further collection. Browser routing limits resources to the assigned document and selected static assets. Scripts, consent state, caching, network location and variant display can differ from a shopper’s browser. The checks cover specific product copy markers, not all page content. This small diagnostic cannot measure visibility lift or sales. A separate approved experiment would need its own sample size, outcome and decision rule.

The [local storefront simulation](storefront-simulation.md) explores three alternative explanations using synthetic saved preferences. It leaves the result of this experiment inconclusive.

## Project workflow

Open the landing hypothesis, choose **Review landing experiment**, then review the protocol in Merchant readiness. The operator starts the run. The agent may read it using `inspect_merchant_readiness`. Ask **“What did the controlled landing experiment show?”** A new project starts without this result. The latest completed project run replaces the previous result. Export merchant evidence before replacing it or refreshing the product pages. A failed launch leaves saved evidence intact.

Version 2 stops on HTTP 403, 429 or 503, marks unattempted assignments and never automatically retries. The first run used version 1, which attempted the full schedule. The updated stop rule has been exercised only against local fixtures. The [browser test](../frontend/landing.test.mjs) uses a synthetic store on loopback. It checks carry-over between visits and isolation across sessions. No live model or merchant is involved in validation.

## Reproduce locally

Run `make setup` on a new checkout. The live driver and local browser test additionally need the pinned Chromium build. Install it once with `cd frontend && ./node_modules/.bin/playwright-core install chromium`. From the repository root use the following offline checks.

```sh
.venv/bin/python -m evaluations.landing
node --test frontend/landing.test.mjs
make check
```

The operator CLI also accepts `--allow-public-reads --output <new-file>` on `gtm_lab.plugins.ai_visibility.experiments.landing`. It runs a separate collection and never imports it into a project. Keep new captures separate from the original evaluation.

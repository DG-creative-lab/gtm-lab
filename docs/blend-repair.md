# Repair a decaf link without overwriting a preference

From **Platforms & sources → Experiment selection**, choose **Test a local repair** and send the draft. The same action appears after a [storefront diagnosis](storefront-diagnosis.md). You can also ask “Can you fix both decaf links in the local reproduction without breaking saved preferences or other blends?”

## Try the selected intervention

The preview starts with House Decaf saved and the Dark Decaf link open. Under the simulated saved-first behaviour, House Decaf would displace the requested Dark Decaf. The selected repair keeps Dark Decaf from the first render through startup.

1. Choose **Open shared page**. House Decaf returns.
2. Open Dark Decaf again. Choose **Save this blend** and return to the shared page. It now shows Dark Decaf. All preference changes stay in the preview and reset on reload.
3. Choose Coconut to check the sold-out state. An unknown selector disables purchase and asks for a link check. The preview never offers a real checkout.
4. Switch the original behaviour and compare either partial change against the selected repair. **Checks by group** shows the denominators.

## What the agent selects

The [planner](../gtm_lab/plugins/ai_visibility/experiments/blend_repair.py) enumerates two independent changes. One uses the exact incoming variant at first render. The second preserves that variant during startup, falling back to a recognised saved choice on the shared page, then House. Browser storage is unavailable to the initial server render in this model. Only a deliberate save changes the preference. Repeated, empty, malformed and unknown selectors cannot silently select another product. An unavailable blend stays identified with purchase disabled.

The [agent](../gtm_lab/plugins/ai_visibility/skills/blend-regression/SKILL.md) reads the checked local results and the active project's diagnosis. It selects the smallest passing change and withholds a proposal on incomplete, stale or failing evidence. The [interactive preview](../frontend/plugins/ai_visibility/BlendRepair.tsx) uses the same [selection function](../frontend/blend-policy.mjs) as the browser evaluation. The earlier diagnosis stays frozen as a baseline.

| Candidate | Passing scenarios out of 4,140 | Example |
| --- | ---: | --- |
| No change | 1,244 | House initially appears on a House Decaf link |
| Startup only | 1,610 | A later correction still leaves the wrong blend on first render |
| Initial render only | 2,340 | Saved House can override House Decaf during startup |
| Both changes | 4,140 | Both links work across all six modelled behaviours |

## What counts as passing

The two hash-matched captures from 17 December 2026 agree on [21 ten-pack offers](../data/examples/grind-ten-pack.json), including Coconut marked out of stock. That dated catalogue supplies identity and availability only. The initial mismatch was archived for House Decaf. Dark Decaf's initial controls and the scripts for every blend are simulated.

Each candidate faces the same 30 URLs, 23 preference states and six original behaviours. The preference states cover all 21 saved blends, no preference and a retired choice. The behaviours cover a fixed default, a reset, saved preference priority, late selection, immediate selection and an already correct initial render. The unchanged cases overlapping the preceding study must reproduce its timelines.

| URL group | Scenarios per candidate |
| --- | ---: |
| House Decaf | 138 |
| Dark Decaf | 138 |
| Other 19 blends | 2,622 |
| Shared page | 138 |
| Six invalid selectors | 828 |
| Two decaf links with tracking parameters | 276 |

The [Chromium driver](../frontend/blend-regression.mjs) renders synthetic DOM states on a reserved local origin, resetting storage between cases. It tests a return to the shared page and a manual choice within each case. The [Python evaluator](../evaluations/blend_regression.py) independently checks the visible label, selected button, hidden field, theme ID, SKU, simulated purchase target, availability and preference. A single failed check rejects the candidate. The 16,560 scenarios share a browser fixture. They are deterministic comparisons and provide no estimate of shopper frequency or sales impact.

## Reproduce and hand off

Use the [local Chromium setup](controlled-experiments.md), then run `make blend-regression` followed by `make check`. The agent uses the resulting [summary](../data/examples/blend-regression.json) without starting Chromium on each chat turn. The record binds the design, diagnosis, browser code, selector and scoring code. To audit the catalogue against the original local captures, run `.venv/bin/python -m evaluations.blend_catalogue /path/to/captures` with `grind.html` and `variant.html` in that directory.

No public page was revisited. Before any real change, reproduce the issue with merchant approval on staging. Compare the saved House Decaf / incoming Dark Decaf case with a fresh profile and the shared page. Verify the actual form submission and availability rules separately. Restore the earlier staging theme on any regression. Keep feeds unchanged until live selection and the submitted destination are verified.

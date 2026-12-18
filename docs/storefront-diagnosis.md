# Why could a decaf link show regular House?

Open **Platforms & sources → Experiment selection → Diagnose the storefront locally** in a replication project with a landing record. Send the prepared question, or ask **Why do both decaf links open regular House?** in the UK Grind project. The [read-only tool](../gtm_lab/plugins/ai_visibility/experiments/diagnosis.py) combines dated reference evidence, any applicable project readings and a local browser replay. Switch the incoming link and saved blend in the answer. These controls replay the recorded simulation without opening a retailer page.

## Locate the first disagreement

Two HTML captures from 17 December 2026 match the SHA-256 values in the [merchant records](../data/examples/uk-merchant-pages.json). The [extracted fields](../data/examples/grind-initial-state.json) show the following initial product state.

| Field | Shared ten-pack | House Decaf selector |
| --- | --- | --- |
| HTML buy relation | House | House Decaf |
| Theme current variant | House · PODTRIAL-H | House · PODTRIAL-H |
| Hidden variant input | 40922412351545 | 40922412351545 |
| Selected button and tasting note | House | House |

The buy relation recognised the House Decaf selector (40922412449849). The theme and product controls still started with regular House. This is the earliest demonstrable split. Whether a script later corrects or resets the selection is unknown. The form's initial value cannot establish what a basket would receive.

The [18 December study](hypothesis-validation.md) recorded House on both decaf URLs and the control in one browser profile. Timing and saved preferences were uncontrolled. The isolated run stopped on HTTP 429 with no selection measurements. The archived pages list Dark Decaf (41179960999993) as an offer. Neither is a capture of a Dark Decaf landing. The fixture explicitly assumes that its controls also start on House and its buy relation follows the selector.

## Choose a discriminating test

The [browser fixture](../frontend/diagnosis.mjs) runs three destinations × three saved states × six behaviours in 54 isolated Chromium contexts. The stages are explicit script steps, independent of elapsed time. The theme value is an initial input. At each step the selected button, note and hidden field must agree. All document requests are fulfilled in memory. No merchant code runs.

If the in-app readings reflect final selections, keeping the initial default, resetting after selection and overriding the link with saved House can each reproduce all three. Each comparison assumes a single unchanged saved choice. An early reading could miss later correction. These are possible explanations under the model. The study cannot assign their probabilities.

The selector chooses the test that minimises the largest remaining group of indistinguishable explanations. It considers the five candidate behaviours because the in-app observation time is unknown. The sixth behaviour is a proposed intervention and stays out of the diagnosis.

**On merchant-approved staging, save House Decaf and open Dark Decaf.** Three distinct values distinguish the requested blend, saved choice and default. First verify that the storefront supports a saved choice and record the initial Dark Decaf HTML. If it differs from the fixture, revise the model. Record changes to the selected button, note and variant input throughout startup.

| Simulated mechanism | Initial | Startup | Settled |
| --- | --- | --- | --- |
| Keep initial theme value | House | House | House |
| Overwrite a correct selection | House | Dark Decaf | House |
| Prefer saved state | House | House Decaf | House Decaf |
| Correct late | House | House | Dark Decaf |
| Honour the link on startup | House | Dark Decaf | Dark Decaf |
| Proposed aligned initial render | Dark Decaf | Dark Decaf | Dark Decaf |

Repeat without a preference and across both links and the shared control. A different timeline or disagreement between fields warrants investigation outside these rules. Check the theme's initial variant binding before changing feed destinations. The proposed change aligns explicit links from initial render and allows saved preferences on the shared page. No checkout, ranking or sales effect was measured.

## Reproduce and audit

With the [local Chromium setup](controlled-experiments.md), run `make diagnosis` and then `make check`. The [evaluation](../evaluations/diagnosis.py) checks assignments, URLs, seeded history, buy targets and all three readings. It passes only destinations, histories and observed transitions to the rule matcher. The matcher must recover all six injected behaviours before the replay is replaced. This checks implementation agreement within a known family of simulations. It does not test an independent language model or estimate accuracy on a live site.

Use `.venv/bin/python -m evaluations.storefront_archive /path/to/captures` to re-extract the two summaries from matching local `grind.html` and `variant.html` files. The extractor checks the source digests before parsing. Raw merchant HTML stays out of version control. Normal replay uses the committed summaries and validates the saved matrix against the assignments and driver.

[Regression tests](../tests/test_diagnosis.py) cover missing, reordered or ambiguous traces, changing identities, disagreement between controls, stale revisions and unsupported causal claims. The [workspace tests](../tests/test_workspace.py) check tool routing, isolation and preservation of project evidence. This module leaves the [earlier two-blend simulation](storefront-simulation.md) and the live access stop intact.

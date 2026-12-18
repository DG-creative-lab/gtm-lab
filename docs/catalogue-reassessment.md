# Reassessing product matches after a replication

An ecommerce lead can check which recommendations now identify a catalogue listing and see the evidence behind each suggested experiment. This workflow currently covers frozen UK Grind decaf pod studies. It leaves the original [replication](cross-platform-replication.md) and the source campaign intact.

## Try it

1. Open **Platforms & sources** in the replication project. Under **Which recommendations match a listing?**, look for a new destination. **Check public product page** reads one supported brand page. A numeric variant link can lead to that check even when the shared page never appeared by itself.
2. Compare the proposed blends, SKU links, pack count and price with the dated merchant evidence. **Add reviewed variants and reassess** saves a new catalogue revision for this project. If a check cannot substantiate the offer, inspect the source in Digital coverage. A stale save requires reloading the current revision.
3. Switch between the two shopper questions. Expand **Match history** to trace the original answer, linked page, captured identity and current interpretation. Inspect **Evidence to check** for disputed prices or attribution.
4. Open **What to test next** for supporting answer IDs, a rival explanation, a controlled change, an outcome and a stopping criterion. **Ask about these matches** prepares a question for the agent. Sending it saves a report under the active catalogue revision. A saved report is a snapshot. The dashboard recalculates from the latest evidence.

## Evidence rules

The [agent tool](../gtm_lab/plugins/ai_visibility/reassessment.py) is read-only. It reuses the project’s paired protocol, recommendation analysis, [source review](../gtm_lab/plugins/ai_visibility/feedback.py), product resolver and existing landing test. Only the discovery endpoint checks merchant data or commits a reviewed proposal. The server rebuilds the proposal from project evidence and checks the catalogue revision. A response URL cannot inject arbitrary product data or give the model permission to fetch a page.

- Preserve the exact selector for replay. Check the allowlisted parent once per review action. A link to an unknown selector cannot inherit a sibling’s identity. The SKU identifies a seller variant. It does not establish equivalence with a supermarket pack.
- Use organic recommendations from eligible pairs on each platform. Controls, unpaired rounds and exploratory answers cannot support the totals. An incompatible recommendation pauses hypotheses. Unfinished studies withhold hypotheses until collection ends.
- Count an answer once per measure and arm, including misses in the denominator. Multiple cards can identify different blends. A shared page may contain the requested product without opening it. A variant URL is a candidate for a landing check. A generic card without an assigned destination cannot gain a listing match just because a product exists.
- Treat a price or attribution discrepancy as a separate check. An identifiable listing can have a disputed offer. Preserve the recorded rankings, picks and review labels. Recheck offer evidence when computing current counts and intervals. Three older Waitrose records across the two Grind studies lack explicit one-off purchase evidence. Their original labels remain visible in the stored reviews, and they no longer count as verified. The dashboard shows all evidence rows. Chat limits visible line detail to sixteen and discloses omissions.
- Prioritise inconsistent cards, then landing behaviour, then exploratory tests supported by repeated competitor choices or occasion-specific selections. The rules propose explanations. They do not establish ranking causes. No experiment, merchant edit or new shopper question runs automatically.

## Acceptance checks

The [replay tests](../tests/test_replication.py) cover proposal isolation, repeated cards, SKU mismatches, wrong pack counts, unknown selectors, excluded rounds, controls and immutable captures. [Workspace tests](../tests/test_workspace.py) exercise persistence, project isolation, stale reviews and the offline tool and skill. Run `make check` for the full suite.

In the 18 December 2026 four-round study, reviewing House Decaf and Dark Decaf added three listing matches on ChatGPT Search, three on Muse and two on Google AI Mode for the compostability question. Five newly linked answers used a shared page and three used selectors. Plain-question matches did not change. One Google answer retained its original Waitrose offer review. Raw consumer answers and project-specific catalogue changes live in the local workspace database.

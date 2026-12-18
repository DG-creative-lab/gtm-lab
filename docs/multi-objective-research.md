# Investigate several research questions together

An ecommerce lead has four open questions about the Grind UK House Decaf ten-pack. When one source blocks access, which question should get the next check? The [recorded trial](http://127.0.0.1:8774/?evaluation=programme) shows the plan before and after each finding. Opening the replay uses local data only.

## Try it in a project

1. Choose **Prioritise research questions** in a new chat or Brief. Select a shopper and send the draft. Review the questions and their prerequisites.
2. Leave **Saved evidence only** selected for zero merchant traffic. An eligible Grind UK plan also offers public page limits. Choose **Prepare combined run** to draft a follow-up in the same chat.
3. Review the allowance, shopper and model before sending. The local planner avoids paid requests but can still visit pages when given an allowance. A connected model can use up to five requests, including the final report decision.
4. Inspect each finding, its evidence and next action. The trace shows proposed checks separately from executed ones. Review any changes to the brief, catalogue or captures before refreshing priorities.

The combined turn has **four checks in total** and a 90-second planning window. A blocked request, a successful read and a lookup of saved evidence each cost one check. The public page limit is a ceiling within those four. The earlier objective-planning turn has its own allowance.

## Who makes each decision?

The [coordinator](../gtm_lab/plugins/ai_visibility/programme.py) rebuilds the available work from the project snapshot and a completed [research agenda](research-objectives.md) in the same chat. An agenda marked for revision, a different shopper or a changed evidence snapshot requires a new plan. The stored operation includes the parent ID and allowance so the same request can replay without another visit.

The [planning loop](../gtm_lab/harness/planner.py) asks the local policy or selected model for an ordered list and executes only the first eligible check. The [skill](../gtm_lab/plugins/ai_visibility/skills/research_programme/SKILL.md) explains when to redirect effort. The host recalculates remaining work after each observation and requires the final decision to cite every check exactly once. An interrupted or invalid plan keeps completed observations without issuing a conclusion.

- **Prerequisites** stay in place for the turn. Safety and missing scope can leave only one ready question. A local check cannot grant a human approval.
- **Retail identity** starts with the unresolved listing. A verified target can be compared with one reviewed retailer. A different barcode must be reviewed separately. A conflict with reviewed evidence pauses public work.
- **Destination** needs room for the shared and variant URLs. The shared page comes first. An unreadable shared page ends this comparison. Inconsistent offers pause public work. The comparison inspects HTML only.
- **Merchant feed** uses the dated export status. A shared link pointing to regular House changes the follow-up and links back to the HTML check. No feed is inferred from a webpage.
- **Shopper evidence** uses the stored response plan and review state. The agent leaves missing answers for collection and review. It never submits a shopper prompt.

Public checks currently cover eligible Grind UK ten-pack pages on Grind and direct listings on Ocado, Waitrose and Peeko. Directory discovery remains in the separate source-selection flow. Other campaigns use their own saved evidence. The model receives the turn text, shopper label, ready questions, tool guidance, remaining plan and compact observations. Only send approved material. The report does not update campaign records or merchant systems.

## Grind trial on 18 December 2026

The [protocol](../evaluations/programme_protocol.md) and runner were frozen in `7d8b369`. The local planner generated a fresh agenda for the Original shopper. One connected run used five model requests, three public attempts and one saved check. The model revised the plan twice.

| Check | Evidence | Consequence |
| --- | --- | --- |
| Ocado | HTTP 403 | The host removed the retailer comparison. Ocado's barcode remains unverified. |
| Shared Grind page | House Decaf offer, regular House HTML buy target (`PODTRIAL-H`) | The feed check moved ahead of the shopper baseline. |
| Grind Decaf selector | House Decaf HTML buy target (`PODTRIAL-D`) | Verify the visible selection in fresh and returning sessions before changing a destination. |
| Saved feed status | No Grind export supplied as of 17 December | Obtain the export and check the destination against the variant. |

Three of four objectives received checks. The shopper baseline was deferred with six answers awaiting review. The recorded run met all five coordination criteria. This case cannot establish model performance on unfamiliar briefs, a shopper's visible selection, availability or visibility lift. The host restricted tool choices, supplied the feed cue and assembled the report. Subsequent changes to short-budget scheduling and validation were tested offline.

## Reproduce without merchant traffic or model spend

The [scorer](../evaluations/programme_score.py) verifies the digest of the [first trace](../evaluations/programme_run.json) and regenerates the [public replay](../frontend/public/programme-study.json). It checks this observed path. It cannot recover the original HTML from the recorded digests. Synthetic cases exercise other outcomes, including failures, contradictory evidence, budgets from zero to four, invalid plans and altered transcripts.

```sh
.venv/bin/python -m evaluations.programme_score
.venv/bin/pytest -q tests/test_programme.py tests/test_workspace.py -k programme
```

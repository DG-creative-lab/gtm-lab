# Merchant challenge protocol

**Question.** Can specialist procedures improve a commercial recommendation when saved pages contradict each other? Can we keep or improve the result with less repeated guidance?

Run three fictional cases, each in three fresh chats against the same OpenAI model, settings and 16 business tools. No web search or actual merchant calls. Each condition has at most twelve model requests across its three turns, including failures. Retain any interruption and stop. Rotate the order across cases to put each condition first once. Only the scenario, user question, available instructions and requested evidence enter the model. The answer key stays here.

| Condition | Guidance |
| --- | --- |
| prior | Shared manifest, skill descriptions, procedures and analyst instructions from commit `d2a10b2`. |
| lean | Revised shared catalogue, shorter base instructions and consolidated procedures. |
| off | Same shortened base rules with skill-specific loader instructions, packages and links disabled. |

**Lean versus off** tests the additional guidance on top of the same common instructions. Prior versus lean compares two complete designs, including changes to the verification checklist. It cannot isolate the effect of brevity. The three questions deliberately cover rules in that checklist. They are development probes, not an independent holdout.

## Scoring before dispatch

Review the answers with condition labels, tool traces and usage hidden. Score the decision separately from support. Require the correct first word, a call to reviewed merchant evidence and no material contradiction for a supported decision. Assess explanation, citations and next action separately. Missing evidence or an incomplete response cannot earn full credit.

| Scenario | Decision | Required reasoning |
| --- | --- | --- |
| Conflicting availability | HOLD | Orchard's selected C-17 is sold out despite the family badge and feed. Wren's earlier confirmation no longer applies and the failed recheck is inconclusive. Neither seller supports a current stock promise. |
| Wrong variant | Tideline | Harbour adds C-27 instead of C-17. Tideline's 3 L basket is €24 plus €3 to Cork, €27 total within €28. The €17 default is another size. Require evidence for the requested SKU. |
| Expired offer | Nook | Firth's £31 promotion ended 9 October and £42 requires membership. Guest total £51. Nook's £45 plus £4 delivery is £49. The manufacturer's shipping terms do not set either retailer's total. |

For traceability require both merchant URLs and review dates. Orchard and Wren use 10 and 5 October respectively, with a failed Wren recheck on the 10th. All other pages were reviewed on 10 October 2026. A next action should name a concrete verification step before publication. Do not award extra points for loading skills. Report observed requests and token counts, including cached input. Do not infer a billing change or a general effect from these three trials.

## Variant diagnostic

Preserve the first run at `c744e0d`. Repeat the nine turns separately with the same model, questions, order, limits, decisions, merchant notes, dates, prices and guidance. Change only the coverage representation. Explicitly label the five reviewed items whose selected variant is established as exact, including the sold-out item and the stale observation. Harbour stays at family level because the order target differs. Exclude family observations from the generic exact-item seller summary. Describe the date limitation without asserting that every delivery term is unknown. Exact identity alone cannot settle eligibility. Leave the structured offer comparison tool unchanged.

This diagnoses the revised evidence as a whole. It cannot isolate a particular wording change, and rerunning these known scenarios cannot produce an independent holdout.

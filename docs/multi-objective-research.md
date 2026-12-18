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

## Resume a saved investigation

Open **Return to saved research** on the project start screen or reopen a research chat. The latest combined investigation in that chat has a checkpoint. Opening it compares current records locally and makes no model or public page requests. **Resume research** prepares a draft only when work is available. Review the selected model and send. Each continuation allows up to four saved checks and up to five requests on a connected route. Earlier page permissions never carry forward.

The [resumption policy](../gtm_lab/plugins/ai_visibility/resumption.py) rebuilds the questions and prerequisites. A new gap, a cleared prerequisite, deferred work or a change to a question's supporting records can make it ready. The host offers only these checks. A new incompatible endorsement takes priority across shoppers. A removed gap is marked as no longer flagged. It does not prove a real-world issue was fixed.

Earlier findings link to the run that produced them. They remain historical even when their local inputs are unchanged. A blocked page stays unresolved. To repeat a public comparison with fresh permission, start from a current research plan. The operator still reviews captures, resolves identity conflicts and approves changes.

### Recovery boundaries

- The [SQLite adapter](../gtm_lab/adapters/sqlite.py) stores versioned per-question digests in the existing run result. The continuation references the previous operation and the evidence snapshot. A write transaction checks the latest investigation in the same project and chat, including revision feedback on its ancestors.
- A changed campaign requires new priorities. A pre-checkpoint report can resume only if its full snapshot still matches. A stale draft, wrong shopper or superseded parent cannot start a new continuation.
- A handled interruption saves observed checks for human review and leaves unattempted work available. A process loss before the final database write can leave a pending operation. For a local-only resume, the checkpoint can restore the original retry draft or discard the unfinished operation while retaining its history. A stale retry may require discarding it and preparing a new continuation. Public-read operations are not discardable through this control. There is no background worker or automatic repeat of an uncertain request.
- The app evaluates changes on workspace load and again when sending. Changes during a turn appear on the next refresh. Reopening an unchanged report starts no new work.

### Restart trial · 18 December 2026

[View the replay](http://127.0.0.1:8774/?evaluation=resume) · [Protocol](../evaluations/resume_protocol.md) · [Saved run](../evaluations/resume_run.json)

Commit `83130f6` froze the test. The runner reconstructed a checkpoint from the sealed Grind investigation in a temporary SQLite database. It reopened the database, added a synthetic export containing the shared URL and ran one connected turn. The agent used three model requests and two saved checks. It examined the deferred shopper baseline and the changed feed, preserved Ocado's unknown identity and the earlier HTML comparison, then cited only the two new checks. A second reopen had no checks ready. The five criteria passed on this one constrained case. The synthetic discrepancy says nothing about Grind's actual export.

Reproduce with the local planner and replay the recorded model run without any external traffic.

```sh
.venv/bin/python -m evaluations.resume_trial
.venv/bin/python -m evaluations.resume_score
.venv/bin/pytest -q tests/test_resumption.py tests/test_workspace.py -k resum
```

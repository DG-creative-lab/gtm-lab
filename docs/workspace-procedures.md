# Workspace procedures

A procedure is a reviewed way of working for one brand and market. For example, a catalogue team might require a pack photograph before it will reconcile two conflicting barcodes. The agent can draft that workflow from a correction and use the approved version in another campaign. Model weights stay unchanged.

## Try it

1. In **Projects → Knowledge base**, add a brand, market and product. Create a project using that saved product. The built-in Grind replay and brief-only projects have no selected library identity.
2. In ordinary chat choose **Draft procedure** and describe the rule. A connected model produces a structured draft in one request. Offline mode creates an editable template from your lines. A reviewer marking an answer for revision can also start a correction from the answer.
3. Try “Draft a procedure: When barcodes disagree for the exact variant, hold merging. Prepare a handoff to the catalogue desk for a pack photograph. Resume only on confirmation. Exclude different sizes.”
4. Inspect the draft. **Review draft** opens the task, scope, trigger, steps, stopping condition and exception. The initial scope is the selected SKU. Choose **All products** only if the text applies to the entire brand and market. Remove product-specific assumptions before widening the scope.
5. Choose **Preview procedure**. Review the existing revision alongside the new one, then **Approve procedure**. Closing the editor keeps the original chat draft out of the reusable library. Unsaved edits are discarded. The draft and user message remain in that chat.
6. Start a second campaign with the same library selection. Ask “Two retailers disagree on the barcode. Can we merge the listings?” In a connected chat look for the guidance title and revision. Offline mode shows the checklist separately and keeps the deterministic evidence report.
7. Open **Projects → Knowledge base → Procedures** for the brand to inspect version history, write a procedure manually, amend an existing record or revoke it. Revocation takes effect on subsequent use. It preserves historical answers and records. A broader approved default can still apply if a product override expires or is revoked.

## How recall works

| Layer | Responsibility |
| --- | --- |
| [Installed skills](../gtm_lab/plugins/ai_visibility/catalogue.py) | Portable methods and the installed tool catalogue remain in the application. Recorded pilot methods remain separate from general campaigns. |
| [Brand library](../gtm_lab/knowledge_base/library.py) | A pinned product, brand, market, facts and policy establish the scope. A brand revision requires new approval of procedures for that version. Archived and superseded versions have no active procedure index. |
| [Procedure repository](../gtm_lab/knowledge_base/procedures.py) | One current workflow per brand, task and optional product. Product-specific guidance takes precedence. The index returns only eligible metadata. The host reads one body when the task matches. |
| [Task selection](../gtm_lab/plugins/ai_visibility/procedure_tasks.py) | Chat uses deterministic keyword matching in order of product identity, destination, offers, visibility and research. Selection missions use identity, destination research uses destination, and general planning uses research. |
| [Analyst and planner](../gtm_lab/harness/procedures.py) | Deliver the selected procedure as advisory data before the first model decision. The connected model interprets the trigger and exceptions. A procedure cannot install tools, approve a search, authorise publication or contact the named team. |

A procedure may arrive for a broad topic even when its narrower trigger does not apply. A paraphrase without a matching term may miss it. These are explicit first-release limits. There is no semantic search, autonomous promotion or transfer of procedures between workspaces.

## Storage and approval

The [shared queries](../gtm_lab/adapters/relational.py) use SQLite locally and one authenticated reviewer schema per hosted workspace. [Migration 3](../gtm_lab/workspace/access.py) installs the procedure table in existing schemas. New invitations receive it on creation. The disposable visitor pilot remains temporary. There are no separate editor and approver roles in a single reviewer workspace.

Only the review API writes approved revisions. The model cannot call it. Previews bind the exact content, version, scope, operation ID and issue time to a digest. The authenticated approval action, version checks and transaction enforce the write. A preview lasts 15 minutes. An exact retry returns the original receipt. A competing change requires a fresh review. Revocation creates a new revision. Expiry dates are inclusive in UTC.

The procedure index contributes to the run version, research snapshot and resume checks. The harness rechecks selected guidance before dispatch and during execution. Revocation cannot retract a request already sent. Reports retain the selected revision. Drafts stay out of ordinary chat recall. Historical offline reports retain their original checklist. Enter only information approved for the connected provider. Pattern checks for credentials, links and contact details are limited.

## Evaluation

[Six live turns](../evaluations/procedure_run.jsonl) with `gpt-6.1-terra` used 11 paid requests, two fictional clients, the same item and SKU, and temporary databases. The [test runner](../evaluations/procedure_trial.py) simulated reviewer approval in those databases. A separate browser test exercised real approval controls using the offline agent.

| Case | Observed result |
| --- | --- |
| Northbell and Dunmere authoring | Two structured drafts, each with its own handoff and size exception. |
| Identical question in new campaigns | Northbell held the merge for a Cedar desk pack photograph. Dunmere held it for a Maple desk supplier certificate. |
| Northbell after revocation | No procedure loaded. The agent asked the operator to identify the owner. |
| Dunmere visibility question | The agent used coverage evidence. The barcode procedure stayed unloaded. |

These are functional examples with one live attempt per case. They establish neither general decision improvement nor reliable trigger recognition across arbitrary tasks. No live shopper searches or merchant calls ran.

Run `.venv/bin/python -m evaluations.procedure_trial` for the offline exercise and `.venv/bin/pytest -q tests/test_workspace_procedures.py` for replay, race, expiry, packet isolation and stale-run checks. The [hosted tests](../tests/test_hosted.py) exercise migration and reviewer isolation. The [browser test](../frontend/hosted.test.mjs) covers editing a draft, approval, reload, recall, amendment and revocation.

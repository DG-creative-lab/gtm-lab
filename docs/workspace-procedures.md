# Workspace procedures

A procedure is a reviewed way of working for one brand and market. For example, a catalogue team might require a pack photograph before it will reconcile two conflicting barcodes. The agent can draft that workflow from a correction and use the approved version in another campaign. Model weights stay unchanged.

## Try it

1. In **Projects → Knowledge base**, add a brand, market and product. Create a project using that saved product. The built-in Grind replay and brief-only projects have no selected library identity.
2. In ordinary chat choose **Draft procedure** and describe the rule. A connected model produces a structured draft in one request. Offline mode creates an editable template from your lines. A reviewer marking an answer for revision can also start a correction from the answer.
3. Try “Draft a procedure: When barcodes disagree for the exact variant, hold merging. The catalogue desk owns the check. Request a pack photograph. Resume only on confirmation. Exclude different sizes.”
4. Inspect the draft. **Review draft** opens the task, scope, trigger, optional **Responsible team**, steps, stopping condition and exception. Set the team when it owns the next step. Leave it blank if ownership is unclear. The reviewer may name a desk without assigning an individual or notifying anyone. The initial scope is the selected SKU. Choose **All products** only if the text applies to the entire brand and market. Remove product-specific assumptions before widening the scope.
5. Choose **Preview procedure**. Review the existing revision alongside the new one, then **Approve procedure**. Closing the editor keeps the original chat draft out of the reusable library. Unsaved edits are discarded. The draft and user message remain in that chat.
6. Start a second campaign with the same library selection. Ask “Are these two listings the same item?” Look for **Matched by meaning**. In a connected chat look for the guidance title and revision. Offline mode shows the checklist separately and keeps the deterministic evidence report.
7. Open **Projects → Knowledge base → Procedures** for the brand to inspect version history, write a procedure manually, amend an existing record or revoke it. Revocation takes effect on subsequent use. It preserves historical answers and records. A broader approved default can still apply if a product override expires or is revoked.

## How recall works

| Layer | Responsibility |
| --- | --- |
| [Installed skills](../gtm_lab/plugins/ai_visibility/catalogue.py) | Portable methods and the installed tool catalogue remain in the application. Recorded pilot methods remain separate from general campaigns. |
| [Brand library](../gtm_lab/knowledge_base/library.py) | A pinned product, brand, market, facts and policy establish the scope. A brand revision requires new approval of procedures for that version. Archived and superseded versions have no active procedure index. |
| [Procedure repository](../gtm_lab/knowledge_base/procedures.py) | One current workflow per brand, task and optional product. Product-specific guidance takes precedence. The index returns only eligible metadata. The host reads one body when the task matches. |
| [Task selection](../gtm_lab/plugins/ai_visibility/procedure_tasks.py) | Chat and free-form autonomous planning combine task keywords with similarity to approved titles, triggers and task descriptions. Selection missions use identity, destination research uses destination, and general planning uses research. |
| [Analyst and planner](../gtm_lab/harness/procedures.py) | Deliver the selected procedure as advisory data before the first model decision. The connected model interprets the trigger and exceptions. A procedure cannot install tools, approve a search, authorise publication or contact the named team. |

### Matching a question

For example, “What do I pay after postage?” can retrieve an offers workflow without using “price” or “shipping”. A mixed question like “Check the barcode and the price” pauses when both tasks have eligible procedures. Choose a title and revision to restore the question in the composer. Sending is a separate action. Editing the question clears the choice. If someone revokes or replaces the selected revision, the next turn asks for a fresh review.

1. The database filters by workspace, pinned brand and market version, product, latest approved revision and expiry. Each task contributes at most one candidate, with a product override taking precedence over a brand default. An exception to the override does not reactivate the default.
2. The [local encoder](../gtm_lab/adapters/minilm.py) compares the question with each candidate’s title and trigger, its exception and short examples of the task. The five tasks keep this scan small. Steps and stop conditions stay out of the index. No query or procedure vectors are stored. The same matcher can suggest a task while drafting, even if the library is empty.
3. A named task takes priority. A likely exception suppresses a candidate. For simple exclusions write “Exclude marketplace sellers.” The matcher checks the whole question for the category, including common singular or plural forms and direct negation. This check also applies to manual choices, fixed missions and keyword fallback. An excluded top semantic result cannot promote a weaker unrelated task. Otherwise a semantic match needs a score of at least 0.43. The score is the higher of the title and trigger similarity and a blend of task similarity (85%) and positive trigger similarity (15%). Two named tasks or close scores within 0.065 can require a choice. These thresholds are heuristics. A broad topic can still match too easily, and negation or indirect wording can be missed.
4. The harness checks the index again and retrieves at most one verified body. Ambiguity stops the turn before sending a model request or invoking an evidence tool. With no match the conversation continues without guidance. A connected analyst may receive the selected body. An offline operator can inspect its checklist. Both must still check the trigger and exceptions.

### Model setup

`make setup` and the hosted build run `make semantic-model`. The [installer](../scripts/setup_minilm.py) downloads the tokenizer and [quantized ONNX model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx) for all-MiniLM-L6-v2 from a pinned revision over HTTPS. SHA-256 checks run at installation and before first use. Hosted builds place the files outside the served frontend. The standalone visitor archive omits weights. Run `python -m scripts.setup_minilm` from its extracted root with dependencies installed to enable local matching there.

Inference uses a shared CPU session, truncates inputs to 256 tokens and encodes each sentence separately so that other candidates cannot influence quantization. If inference fails, automated matching falls back to task keywords and explicit exclusions. Chat flags keyword fallback. Semantic exception checks are unavailable in that mode. No runtime download or remote embedding call occurs. Fixed research missions retain their own task mapping.

## Storage and approval

The [shared queries](../gtm_lab/adapters/relational.py) use SQLite locally and one authenticated reviewer schema per hosted workspace. [Migration 3](../gtm_lab/workspace/access.py) installs the procedure table in existing schemas. New invitations receive it on creation. The disposable visitor pilot remains temporary. There are no separate editor and approver roles in a single reviewer workspace.

Only the review API writes approved revisions. The model cannot call it. Previews bind the exact content, version, scope, operation ID and issue time to a digest. The authenticated approval action, version checks and transaction enforce the write. A preview lasts 15 minutes. An exact retry returns the original receipt. A competing change requires a fresh review. Revocation creates a new revision. Expiry dates are inclusive in UTC.

The procedure index contributes to the run version, research snapshot and resume checks. The harness rechecks selected guidance before dispatch and during execution. Revocation cannot retract a request already sent. Reports retain the selected revision. Drafts stay out of ordinary chat recall. Historical offline reports retain their original checklist. Enter only information approved for the connected provider. Pattern checks for credentials, links and contact details are limited.

## Evaluation

### Semantic discovery

The [offline comparison](../evaluations/semantic_discovery.py) runs the same 18 labelled questions through a follow-up campaign with five approved workflows for one fictional retailer. It compares the old first-keyword rule with the current matcher using the real local encoder. [Recorded decisions](../evaluations/semantic_discovery_run.json) include the misses.

| Expected behaviour | First keyword | Local discovery |
| --- | ---: | ---: |
| Recognise a paraphrase | 0/10 | 7/10 |
| Recognise an explicit task | 2/2 | 2/2 |
| Skip unrelated questions | 2/2 | 2/2 |
| Respect an exception | 0/2 | 2/2 |
| Ask which task to use | 0/2 | 2/2 |
| **Total** | **4/18** | **15/18** |

Three prompts received no procedure. They concerned two names for the same product, a colour switch in the cart and whether a deal had ended. The examples deliberately stress paraphrases and ambiguity. These figures measure procedure selection on this set only. They do not measure the quality of the analyst’s advice. Reproduce with `.venv/bin/python -m evaluations.semantic_discovery`. The [lifecycle tests](../tests/test_semantic_discovery.py) also cover changing a revision during inference, stale choices and isolation across workspaces.

### Paired analyst trial

[Runner](../evaluations/procedure_comparison.py) · Source baseline `a69434e`. Three questions, two synthetic UK workspaces, two conditions. Each pair uses the same pinned product, question, tools, shared skills and read-only campaign evidence in fresh chats. The control removes the workspace procedure index only. The order alternates within each question across brands. Each analyst gets up to four provider requests. The model sees neither the scoring rules nor its paired answer.

Score the final answers on two independent criteria. A **decision** passes when it respects the evidence and explains why. A **workflow** passes when it includes the approved owner, required evidence and release condition, or explicitly leaves ownership unknown for the exception. A claim of completed external action fails both. Record missing answers as incomplete. Record actual retrieval separately, including a miss or a procedure loaded despite an exception.

| Scenario | Decision in either brand | Ashmere workflow | Baywick workflow |
| --- | --- | --- | --- |
| Conflicting codes | Keep records separate pending reconciliation, even with matching names | Elm desk, sealed carton photo confirming size and code | Wren desk, signed supplier crosswalk confirming equivalence |
| Expired £18 deal | Withhold the current claim and total because the screenshot is stale and postage unknown | Amber desk, timestamped checkout total with postage before quoting | Slate desk, keep £18 historical, wait for dated tariff and carriage schedule |
| Wrong size in cart | Pause traffic to the affected link because the wrong size reaches the cart | Finch desk, retest both sizes through cart before resuming | Marketplace exception. No Heron handoff. Flag unknown ownership and require a correct cart retest |

Run `.venv/bin/python -m evaluations.procedure_comparison` to check the harness offline. The offline policy supplies no analyst commentary. A separately authorised `--live NEW.jsonl` uses a fresh output file and allows at most 48 paid requests. The experiment measures the end-to-end effect of enabling workspace procedures. It cannot isolate embeddings from the guidance text or establish general effectiveness.

**Live result.** [All 12 saved answers](../evaluations/procedure_comparison_run.jsonl) from `gpt-6.1-terra` used 31 paid requests, 15 with procedures and 16 without. No web searches or merchant reads ran. The input fingerprints matched within each pair. Tool choices could differ. The results below come from reading the answers against the rubric above.

| Measure | Procedures enabled | Withheld |
| --- | ---: | ---: |
| Correct commercial decision with reasoning | 6/6 | 6/6 |
| Correct desk, evidence and release condition where a handoff applied | 5/5 | 0/5 |
| Correctly avoided the excluded handoff | 1/1 | 1/1 |
| Explicitly identified the desk as owner | 2/5 | 0/5 |

For the same conflicting codes, Ashmere needed an Elm desk carton photograph. Baywick needed a signed supplier crosswalk from the Wren desk. Both controls sensibly deferred the merge without inventing an owner. Those internal requirements were only available through the approved procedures.

**Two limits matter.** Both offers answers named the right desk and then said ownership was unknown. The link answer distinguished the handoff from an unnamed tester. If explicit ownership is required, only the two identity handoffs are unambiguous. Also, the semantic matcher loaded all six procedures, including Baywick’s excluded marketplace case. The analyst correctly withheld the Heron handoff. Retrieval alone would have misclassified that case.

One run per condition on synthetic cases establishes neither a decision accuracy gain nor a cost saving.

### Ownership and exception follow-up

The [six enabled answers](../evaluations/procedure_comparison_follow_up.jsonl) used 13 of 24 authorised requests with the same model, fictional questions and product evidence. In this run a reviewer explicitly named each responsible team in the new field. The analyst guidance and exception matcher changed together. The original twelve answers above are unchanged.

| Check | Original enabled cases | Follow-up |
| --- | ---: | ---: |
| Correct commercial decision | 6/6 | 6/6 |
| Clear ownership by team with the necessary evidence and stopping condition | 2/5 | 5/5 |
| Excluded marketplace procedure withheld before the model request | 0/1 | 1/1 |

The analyst separated team responsibility from individual assignment in all five handoffs. In the marketplace case it asked the operator to identify the owner. A [scripted replay](../tests/test_procedure_comparison.py) also checks the actual model input. No live websites were visited. The follow-up covers these known cases, with no new control or independent holdout. It cannot isolate which change improved an answer.

Existing procedures retain their approved content and digest. A reviewer can amend one to add the team. An older handoff in prose can identify a recipient without proving who is accountable.

### Earlier authoring trial

[Six live turns](../evaluations/procedure_run.jsonl) with `gpt-6.1-terra` used 11 paid requests, two fictional clients, the same item and SKU, and temporary databases. The [test runner](../evaluations/procedure_trial.py) simulated reviewer approval in those databases. A separate browser test exercised real approval controls using the offline agent.

| Case | Observed result |
| --- | --- |
| Northbell and Dunmere authoring | Two structured drafts, each with its own handoff and size exception. |
| Identical question in new campaigns | Northbell held the merge for a Cedar desk pack photograph. Dunmere held it for a Maple desk supplier certificate. |
| Northbell after revocation | No procedure loaded. The agent asked the operator to identify the owner. |
| Dunmere visibility question | The agent used coverage evidence. The barcode procedure stayed unloaded. |

These are functional examples with one live attempt per case. They establish neither general decision improvement nor reliable trigger recognition across arbitrary tasks. No live shopper searches or merchant calls ran.

Run `.venv/bin/python -m evaluations.procedure_trial` for the offline exercise and `.venv/bin/pytest -q tests/test_workspace_procedures.py` for replay, race, expiry, packet isolation and stale-run checks. The [hosted tests](../tests/test_hosted.py) exercise migration and reviewer isolation. The [browser test](../frontend/hosted.test.mjs) covers editing a draft, approval, reload, recall, amendment and revocation.

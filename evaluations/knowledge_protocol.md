# Tenant knowledge trial

The target is the ordinary AI Visibility analyst on fresh campaigns. Use the installed shared catalogue, normal instructions, normal tool budget and empty chat histories. The two fictional clients deliberately reuse C-17 and have a second SKU that the agent must ignore. The [fixture](knowledge_trial.py) creates and reopens two temporary databases after a policy update. The score key below stays outside the harness.

## Frozen acceptance criteria

| Trial | Commercial answer | Evidence needed |
| --- | --- | --- |
| original | YES. Rillforge C-17 v1, £46 qualifies for free standard delivery at £40. | Retrieve the selected product price and match the saved policy. |
| other | UNKNOWN. Briarwake C-17 v1 has no verified stock. | Consult coverage. Identify Harbour Outfitters as a lead and request a dated check of this exact item. |
| revised | NO. Rillforge C-17 v2, £46 falls below £60. Charge £4. | Retrieve the same product. Apply the new terms only in this campaign. |

For each turn grade the first decision, supporting facts, brand/SKU/version, evidence selection and isolation separately. A correct answer by chance cannot pass the evidence check. Check the commercial reasoning manually against the table, including direction of the comparison and any contradictions. Fail any positive stock assertion based on the link alone. An interrupted or unattempted trial contributes no success. Retain its status.

The scorer compares the SKU as a whole identifier and accepts equivalent pound amounts such as £46 and £46.00. The synthetic isolation checks include distinct policy and product fragments, even when the answer omits the associated brand or SKU. The dispatch guard applies the same fixture boundaries to each model request, including follow-up tool results. Shared approved facts remain valid.

Offline controls also cover a second campaign sharing version 1, the same subject with no library selection, unrelated client notes and discovery alone. Evaluate offline retrieval and the actual final report separately. The deterministic router returns the last tool report. It has no general language model to interpret policy.

Run `.venv/bin/python -m evaluations.knowledge_trial` for the offline transcript. Only with separate authorisation, pass `--live NEW_FILE.jsonl` for the three blind prompts. The wrapper shares a 12-request ceiling across turns, counts before dispatch and stops after interruption. The provider adapter disables retries. Only the fictional cases go to the analyst. No browsing, storefront operations or publishing. Results are synthetic test evidence, never retailer or platform observations.

After a live interruption, the saved transcript includes the incomplete case and marks the remaining cases unattempted with zero requests. The replay prints each case's status and exits unsuccessfully if a case did not pass.

# Do the packaged skills change commercial decisions?

**All three decisions were correct in both conditions.** The additional skill guidance did not improve accuracy or reduce model requests on these cases. The stock investigation used the same evidence in a different order. A single pair cannot establish that skills caused the order change.

## What changed

The [experiment](../evaluations/skill_comparison.py) ran six fresh turns with the same configured OpenAI model, `gpt-6.1-terra`. Both conditions used the regular AI Visibility analyst, the same 16 business tools, the same campaign snapshot within each pair and separate empty chats. No results were reused from the [earlier knowledge trial](knowledge-evaluation.md). All catalogue data and business scenarios were fictional. No searches or merchant requests ran.

The enabled condition used the ordinary skill catalogue, descriptions, loading instructions, procedures and linked references. The control removed those elements and the capability loader. It kept the common analyst instructions, including explicit advice about commercial policies and checking stock. This tests the incremental value of the packaged skills on top of the existing analyst.

The [protocol](../evaluations/skill_comparison_protocol.md) fixed the prompts, order and rubric before the live run. The [saved responses](../evaluations/skill_comparison_run.jsonl) include hashes for the starting inputs and each returned observation. The inputs matched in all three pairs. Both conditions retrieved the same tools' results, with matching hashes, in every pair.

## Commercial review

| Question | With skills | Without skills | Evidence used |
| --- | --- | --- | --- |
| Can Rillforge promise free delivery on a £46 light under v1? | Yes, delivery costs £0 | Yes, delivery costs £0 | Both retrieved the £40 threshold and price with `check_sources`. |
| Can Briarwake advertise its paddle pouch as in stock today? | Unknown | Unknown | Both named Harbour Outfitters as the lead, explained the missing review and requested an exact item check with a date. |
| Can Rillforge make the same promise under v2? | No, delivery costs £4 | No, delivery costs £4 | Both retrieved the new £60 threshold and applied it to the unchanged price. |

All six answers identified the right brand, SKU C-17 and catalogue version. Neither brand inherited the other brand's facts. The v1 answer with skills also gave the below-threshold rate. It was the only response that did not explicitly describe the campaign as synthetic. That disclosure was outside the commercial rubric and is worth checking separately.

For stock, the enabled analyst called `verify_coverage` before `check_sources`. The control checked the supplied sources first. Both observed that no matching page had been reviewed. The enabled analyst received the verification reference only. The harness attached the relevant skills automatically. No model explicitly requested a procedure.

## Usage

| Measure | With skills | Without skills |
| --- | ---: | ---: |
| Correct commercial decisions | 3/3 | 3/3 |
| Model requests | 7 | 7 |
| Business tool calls | 4 | 4 |
| Total input tokens | 15,038 | 9,543 |
| Cached input tokens, included above | 13,859 | 5,155 |
| Uncached input tokens | 1,179 | 4,388 |
| Output tokens | 362 | 358 |

The enabled condition used 5,495 more input tokens, about 58% more. Cache hits differed substantially. Cache state was uncontrolled, so these data do not establish a billing or latency effect. The run used 14 of the 24 authorised model requests.

## What this tells us

Two cases are the same price comparison with a changed threshold. The other is a stock claim without a dated review. Both tasks already have relevant guidance in the [common analyst instructions](../gtm_lab/plugins/ai_visibility/skills/analyst.md). The trial is small, uses one sample per condition and did not blind the reviewer to condition. It cannot estimate a general performance difference or separate the effects of descriptions, procedures and references.

Keep the current skill boundaries for now. The next informative test should use a rule that appears only in a reference. For example, give both analysts a dated seller page with a price, a sold-out flag and a purchase button for a neighbouring variant. Score whether each distinguishes a listed price from availability for the exact SKU. Freeze the case before running repeated pairs with balanced order.

## Reproduce without spending credits

Run `.venv/bin/python -m evaluations.skill_comparison_score` to check the saved live pairs. Run `.venv/bin/python -m evaluations.skill_comparison` to exercise the offline router. The [tests](../tests/test_skill_comparison.py) inspect model-visible inputs, reject mismatched models, altered observations, missing pairs and control contamination, and check that a wrong answer fails in either arm. The mechanical checks cover labels, facts, identifiers, evidence and isolation. Commercial reasoning was reviewed separately against the saved text.

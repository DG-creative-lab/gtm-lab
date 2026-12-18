# From a campaign brief to research questions

Open **Prioritise research questions** from a new chat or Brief in the [demo](http://127.0.0.1:8774/). Choose the shopper. Add a focus, such as checking the landing link first, or send the broad question. The plan uses saved campaign records. No public pages, search tools or merchant actions run in this mode.

## Example for the Grind ecommerce lead

The bundled brief asks whether Grind should ask Ocado to clarify machine compatibility. With the Original shopper and no reviewed answers, the local planner returns four objectives.

| Priority | Decision and evidence | Next investigation |
| --- | --- | --- |
| 1 | Is Ocado selling the same House Decaf ten-pack? The blend and barcode remain unresolved. | Compare [product records](http://127.0.0.1:8774/?products=1). Check packaging or request the Ocado identifier. A [reference check](source-selection.md) at Waitrose and Peeko cannot settle Ocado’s identity. |
| 2 | How often do assistants recommend the product for this shopper? Six planned answers await review. | Start with UK-01 in [AI responses](http://127.0.0.1:8774/?responses=1). Record each platform separately. |
| 3 | Does the recommended link select Decaf? The saved HTML buy targets differ. | [Check the links](autonomous-research.md) and verify the visible blend in an authorised browser test before proposing an edit. |
| 4 | Does the merchant export describe the intended variant? No export is supplied. | Compare current feed fields in [Merchant readiness](http://127.0.0.1:8774/?merchant=1). |

These priorities represent the initial project snapshot. A different shopper, explicit research focus or new evidence can change them. A ready question can be investigated independently. **Prepare combined run** opens a [shared investigation](multi-objective-research.md) across ready questions. A waiting question lists its prerequisites. Follow-up buttons open a record or prepare a draft. Sending a separate live research draft can contact public sites, even with the local planner.

## Where the decisions come from

The [mission](../gtm_lab/plugins/ai_visibility/objectives.py) and [skill](../gtm_lab/plugins/ai_visibility/skills/research_objectives/SKILL.md) use three local evidence areas for any active campaign and a fourth for eligible Grind UK ten-pack studies. A connected model orders the checks and proposes a question for each observed gap. The local planner uses templates and relevance to the request and campaign goal. Both use the same validation. Priority reflects risk and relevance. No visibility uplift is estimated.

- **Scope** checks the decision, product, market, shopper and platform tracks. Missing scope blocks narrower work. Unclear fit needs clarification before scoring recommendations.
- **Shopper evidence** counts eligible operator reviews for the selected shopper. A platform without a planned task, a pending answer, an unknown review and an observed absence are different states. An incompatible endorsement for any shopper takes precedence. An excluded shopper calls for a check on inappropriate endorsements.
- **Product evidence** checks registered sources and annotated support for proposed claims. A source count alone cannot validate content. The Grind comparison uses reviewed pack, blend and identifier records.
- **Destination evidence** compares saved HTML, selection observations and export status. Browser behaviour and platform ingestion require separate verification.

The host requires one question per observed gap, all evidence references and a valid dependency order. It supplies the grounding, suggested next step, slot and application destination. Model prose never determines which tool may execute. The host checks question structure, not its semantic accuracy. The lead should review wording and evidence before acting.

The [planner](../gtm_lab/harness/planner.py) allows up to four local checks and five model requests within 90 seconds. Only the question, selected brief fields, shopper, tool guidance, planning state and compact findings are sent to a configured model. Raw answers, reviewer notes, uploaded documents and earlier chats stay out of the packet. Saved chat operations are replayable. The UI marks an agenda stale when refreshed workspace evidence differs and offers a new draft. It never treats a draft as a completed investigation.

## Model evaluation

[Inspect both attempts](http://127.0.0.1:8774/?evaluation=objectives) · [Protocol](../evaluations/objectives_protocol.md) · [Offline scorer](../evaluations/objectives_score.py)

Fernwick is a fictional UK bottle cap seller. A reviewed answer recommended a 28 mm cap to a 42 mm bottle owner. The model initially saw the selected 28 mm shopper and brief. It received structured gap identifiers and facts as it requested the evidence. The expected ranking and reference questions were withheld.

| Attempt | Model requests | Local checks | Outcome |
| --- | --- | --- | --- |
| [First trial](../evaluations/objectives_run.json), frozen in `b5fc9df` | 4 | 3 | The proposed evidence references failed validation. No agenda was issued. The rejected payload was discarded, so the exact values are unknown. |
| [Diagnostic](../evaluations/objectives_diagnostic.json), revised format in `268c180` | 4 | 3 | The same fixture passed all five checks after tightening the final response schema. The model ranked safety, scheduling, product support and outstanding review in that order. |

The diagnostic distinguished the missing Assistant Bay task from T2 on Assistant Pine. T1 recorded an absence. T2 still requires collection or review. The model’s phrase “unreviewed T2 answer” does not establish that an answer already exists. The host requires safety precedence, so the result measures compliance under constraints. Neither trial demonstrates general reliability on new briefs.

The [offline tests](../tests/test_objectives.py) exercise all 24 permutations of the four priorities, stale and exploratory evidence, missing scope, shopper changes, invalid proposals and eight transcript mutations. [Workspace tests](../tests/test_workspace.py) check isolation and replay. Reproduce without model credits or merchant traffic.

```sh
.venv/bin/python -m evaluations.objectives_score
.venv/bin/pytest -q tests/test_objectives.py
make check
```

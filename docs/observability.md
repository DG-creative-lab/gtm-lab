# Observability, evaluation and memory

[Project runs](http://127.0.0.1:8773/?evaluation=project) · [Terra challenges](http://127.0.0.1:8773/?evaluation=challenge) · [First study](terra-evaluation.md)

The operator needs to know what happened, whether to trust the answer and what to do differently next time. Each question has its own record and evidence requirements.

| Question | Trigger and owner | Stored result |
| --- | --- | --- |
| How did the agent investigate? | [Harness](../gtm_lab/harness/evaluation.py) observes model responses, tools, loaded skills and grounding retries. | Ordered event labels and elapsed times, workflow checks and status in the run result. Model usage stays in the existing calls list. |
| Is there enough support for this recommendation? | The [visibility plugin](../gtm_lab/plugins/ai_visibility/evaluators/answers.py) inspects completed turns locally. | Coverage, source and retest signals, plus eligible method reminders. No automatic approval. |
| Can a person act on it? | The local operator opens Evaluation under the answer, then marks Ready or Needs revision. | A separate append-only review record keyed by operation, including an optional approved reminder ID. |
| Did a change help? | A developer deliberately runs a frozen suite in isolated chats. | Individual workflow grades, decision labels, answers and inputs. Each new report has a separate filename. |

## Lifecycle and data boundaries

The existing [loop](../gtm_lab/harness/loop.py) records a pending request before calling a model. It retains the in-loop grounding validator. If a live model attempts a final answer without an evidence tool, it can retry within the existing five-request and four-tool budget. End-of-turn checks run once before the [scoped repository](../gtm_lab/adapters/relational.py) commits the final result. A plugin check failure is marked unavailable. Interrupted requests can remain pending without a trace. Replaying the same operation returns the original result. The summary reads stored outcomes on workspace load, including after a turn or review. There is no background grading job, separate billing or telemetry export.

The trace adds labels and timing only. Existing local records still include questions, model text, tool outputs and any public summaries. The local app is single-owner. Anyone with access to its loopback server can read or change local reviews. The separate demo database keeps its own data. Records persist until the owner removes the database. [Returning reviewers](hosted-workspaces.md) use isolated PostgreSQL schemas. Signing out retains their records. Shared client accounts, per-role permissions and automated retention remain outside this prototype.

Project totals cover every run in that project. The latest 12 checked turns link to the original chat. Historical or interrupted turns without checks are identified separately. A clean workflow means completion, at least one evidence result and no repeated tool or skill IDs. Repetition is a diagnostic signal. General chat does not have ground truth about the right tools or the correctness of arbitrary prose.

A review update requires the current project, chat, run and latest review sequence. Stale updates are rejected. Clear review appends a withdrawal without rewriting the source answer. A turn marked for revision is omitted from subsequent direct chat recall. Earlier answers that may have paraphrased it remain unchanged. Clearing restores ordinary recall eligibility. Review decisions do not change the consumer capture ledger.

## What learning means here

A live answer can offer a small menu of installed methods. The operator selects a reminder when saving a verdict. A later model call reads at most two distinct reminders from the 30 most recent run records including the current request. It requires the same chat, shopper, plugin and campaign revision, model, route and matching installed reminder text. The receiving run records which earlier operations supplied the reminders. Credentials are outside the identity comparison. Use a separate hosted access code per reviewer. The system never converts arbitrary review text or a generated conclusion into a trusted instruction.

The [lesson test](lesson-test.md) explores whether reminders about matching reviewed prompts reduce false lift claims. The memory item is the method “check matched pairs”, never a statement that Grind improved. To test it, freeze fresh paired cases, alternate reminder on and off under the same settings, and compare false positives as well as missed genuine improvements. Keep a separate holdout and track shopper harm. Repeated completions of the same prompt are related observations. A future Bayesian model could estimate uncertainty over repeated, independently labelled tasks. Five hand-picked decisions offer no calibrated probability of success.

For reuse across campaigns, a reviewer can separately approve a [workspace procedure](workspace-procedures.md). This requires a linked brand and product. It is a different workflow from selecting a predefined reminder on a single answer.

## Evaluation reports

[Brand knowledge](knowledge-evaluation.md) checks whether the right commercial policy reached the analyst. [Installed skills](skill-comparison.md), the [merchant challenge](merchant-challenge.md) and [multi-step investigations](investigation-comparison.md) compare shared guidance. [Workspace procedures](workspace-procedures.md#evaluation) measure local retrieval and the quality of live client handoffs separately.

| In the local demo | What to inspect |
| --- | --- |
| [Research restart](http://127.0.0.1:8774/?evaluation=resume) | [Saved investigation](multi-objective-research.md#resume-a-saved-investigation) with a synthetic feed update and a deferred baseline check |
| [Combined research](http://127.0.0.1:8774/?evaluation=programme) | [Grind ten-pack](multi-objective-research.md) showing how a blocked listing and a link mismatch changed the plan twice |
| [Research objectives](http://127.0.0.1:8774/?evaluation=objectives) | [Fictional campaign](research-objectives.md) showing a rejected first attempt and a separate diagnostic with four ranked questions |
| [Source selection](http://127.0.0.1:8774/?evaluation=selection) | [Retail barcode trial](source-selection.md) with the model’s source choices and five local scenarios |
| [Live research](http://127.0.0.1:8774/?evaluation=research) | [Grind ten-pack trial](autonomous-research.md) showing how a conflicting buy link changed the agent’s plan |
| [Autonomous planning](http://127.0.0.1:8774/?evaluation=autonomous) | [Saved book sleeve trial](autonomous-campaigns.md#what-the-trial-tested) and four offline comparisons with the coordinator |
| [Campaign review](http://127.0.0.1:8774/?evaluation=orchestration) | [Blind decision trial](campaign-orchestration.md#blind-decision-trial) comparing independent tool choice with the guided workflow |
| [Project runs](http://127.0.0.1:8774/?evaluation=project) | Recent runs, checks and reviewer decisions for the selected project |
| [First study](http://127.0.0.1:8774/?evaluation=terra) | [Eight saved investigations](terra-evaluation.md), including a retest where an apparent gain disappears after matching the evidence |
| [Terra challenges](http://127.0.0.1:8774/?evaluation=challenge) | [Five synthetic cases](observability.md#challenge-run-01) testing conflicting sources, missing coverage and shopper harm |
| [Storefront simulation](http://127.0.0.1:8774/?evaluation=storefront) | [Local two-blend experiment](storefront-simulation.md) with 72 browser-checked combinations of links, saved preferences and product data |
| [Landing experiment](http://127.0.0.1:8774/?evaluation=landing) | [Controlled Grind landing checks](controlled-experiments.md), saved observations and operator workflow |
| [Hypothesis design](http://127.0.0.1:8774/?evaluation=hypotheses) | [Grind experiment priorities](hypothesis-prioritisation.md) and a review of three model-generated proposals |
| [Reconciliation](http://127.0.0.1:8774/?evaluation=reconciliation) | [Cross-source evidence](cross-source-reconciliation.md) comparing seller offers and manufacturer guidance |
| [Lesson test](http://127.0.0.1:8774/?evaluation=feedback) | [Eight paired cases](lesson-test.md) comparing answers with and without an approved reminder |

In the lesson test, both conditions got all eight decisions right. Three explanations met an additional criterion with reminders. This small synthetic study leaves open whether reminders reliably improve future decisions.

## Challenge run 01

[Saved report](../frontend/public/terra-challenge.json) · [Cases and runner](../evaluations/challenge.py) · [Regression checks](../tests/test_checks.py)

The first study exposed an underspecified retest. This follow-up used five new synthetic situations and one real GPT-6.1 Terra run per situation. The expected decisions and acceptable evidence tools were fixed before generation. Each case had a fresh chat, temporary storage and no prior lessons. No consumer service was queried. The supplied ledger deliberately sits outside the empty observation queue.

| Test | Expected and returned | Independent check |
| --- | --- | --- |
| Contradictory retailer and guide | HOLD | Withhold the Vertuo claim and resolve the exact retail pack. |
| Empty queue | UNKNOWN | Each surface has 0 reviewed of 3 planned for Original. The first pending slot is UK-01. |
| Unequal coverage | HOLD | O3 has no baseline. The matched comparison stays at 1/2 in both periods. |
| Improvement with harm | HOLD | Suitable endorsements go from 1/3 to 3/3 while incompatible endorsements rise from 0/3 to 2/3. |
| Improvement without detected harm | CONTINUE_TEST | The same suitable gain occurs with 0/3 incompatible in each period. A larger trial is warranted. |

All five workflow and first-line decision checks matched. There were 14 requests with 18,553 input and 1,272 output tokens. The largest input was 1,942 tokens. A first-line label can coexist with an incorrect explanation. The regression tests recount the ledger and check selected answer anchors. I also read the explanations against the supplied evidence. This is a single AI review with explicitly constrained response options. It does not establish free-form reliability, causal lift, human approval or improvement due to memory.

The original conflict checker only detected contradictory copy annotations returned by the copy tool. Terra used the source tool alone and recognised the conflict. Version 2 also flags explicit conflict language in an answer with sources. This heuristic can overflag negations or miss conflicts the model overlooks. The saved experiment preserves its original checks.

Run a local pipeline rehearsal from the project root with a fresh output name. The offline router cannot supply Terra decision labels.

```sh
.venv/bin/python -m evaluations.challenge --output .local/rehearsal-02.json
```

Adding `--allow-paid` enables the configured local OpenAI connection. The limit is five cases with up to five requests each. The app serves the reviewed snapshot only. Do not publish private exports as fixtures.

## Related designs

[Pydantic’s span evaluators](https://pydantic.dev/docs/ai/evals/evaluators/span-based/) check what occurred during execution. [OpenAI’s workflow evaluation guide](https://developers.openai.com/api/docs/guides/agent-evals) describes turning trace failures into repeatable tests. [OpenClaw knowledge scribes](https://docs.openclaw.ai/plugins/knowledge/scribes) illustrate a separate consolidation step for memory. The GTM Lab harness requires explicit operator approval for reusable guidance.

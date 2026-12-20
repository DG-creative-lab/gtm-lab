# AI Visibility Scan · Grind pilot

> Historical proposal. For current setup and evidence collection, use [project onboarding](onboarding.md) and [the operator walkthrough](grind-walkthrough.md).

**Workflow proposal v2 · 16 December 2026**  |  [Interactive walkthrough](visibility-walkthrough.html) · [Platform evidence](visibility-platforms.md) · [Collection schedule](../data/pilots/grind-fieldwork-v1.csv) · [Offer log](../data/pilots/grind-offers-v1.csv)

## The decision for the ecommerce lead

**When do UK shoppers looking for decaf eco pods see Grind, when is it a suitable choice, and what could improve that outcome?** Start with the [editable discovery brief](../data/examples/grind-discovery.md). The product description and audience are working assumptions. Confirm the exact UK variant, supported machines and composting claims.

| Stage | What the lead and agent produce | Decision before continuing |
| --- | --- | --- |
| Clarify | Objective, product, market, shopper needs, optional demographics and selected platforms | Lead approves scope. Keep a question open if it changes who should receive a recommendation. |
| Map coverage | Dated inventory of brand pages, retailer offers, reviews and public discussions | Identify matching variants and contradictions. A page’s existence alone cannot establish that an assistant retrieved it. |
| Design the baseline | One relevant task plus an ambiguous and a wrong-fit control, with repeats and a held-out paraphrase | Verify fit, access, consent and budget. Keep surface-specific denominators. |
| Diagnose | Compare suitable recommendations, factual accuracy, competing offers and destination by shopper | Investigate wrong-fit results first. For recurring misses check stock, price and source coverage. |
| Choose a test | Smallest reversible change with a named owner, comparison, prediction and stop condition | Require a credible signal and a counterexample check. Allow a decision to make no change. |

**Example of how to narrow the question.** If the exact product is available but absent across several services, check eligibility and source coverage. If it appears but a seller link points to another variant, investigate the offer mapping. Only pursue copy when the relevant description could plausibly be the problem. The pilot below works through that last branch.

Should Grind ask Ocado to move machine compatibility into the short description of its decaf ten-pack? Would that help Original owners choose a suitable box while helping Vertuo owners avoid it? **Hold the retailer request until we verify the exact pack and find a relevant error or uncertainty in a real answer.** No consumer results are asserted here.

A shopper can choose Grind from another seller, choose a rival on Ocado, see a warning about Grind, or never see the product. Each calls for a different action. Record the product recommendation, seller and ability to reach a matching offer separately. A link is the furthest this pilot follows the purchase journey.

This is the first application of [The Invisible Shortlist](https://ai-knowledge-hub.org/library/the-invisible-shortlist/) to the campaign. Its distinction between access to information, the allocation of attention and ability to act gives us three different experiments. The hidden set of candidates remains unknown. The displayed shortlist is observable.

Use [Digital coverage](digital-coverage.md) for the inventory. The [first public scan](../data/pilots/grind-uk-coverage-v1.json) contains seller and discussion evidence. It supplies no observations of AI recommendations.

## Campaign map

```mermaid
flowchart TD
  Q[Clarify brief and select platforms] --> R[Map brand, retail and independent sources]
  R --> A[Approve baseline and freeze the study] --> B[Collect first answers and record gaps]
  B --> C[Verify products, sellers and claims]
  C --> D{Can we locate a problem?}
  D -->|Missing evidence| B
  D -->|No relevant failure| X[Keep current listing and monitor]
  D -->|Plausible constraint| E[Write competing explanations and predictions]
  E --> F[Replay one change in controlled conditions]
  F --> G{Holds up on unseen cases?}
  G -->|Fails or depends on assumptions| H[Revise hypothesis or collect a discriminating case]
  H --> E
  G -->|Promising and no harm detected| I[Lead reviews limited field test]
  I -->|Change approved and confirmed live| J[Repeat matched observations with a comparison]
  J --> K[Continue, investigate or revert]
  K --> A
```

**Two kinds of evidence enter this loop.** Observations tell us how a named service answered under recorded conditions. Interventions in a local environment tell us what changes under our assumptions. Freeze a prediction before looking at the next real observation. A simulation can suggest a field test. Only field evidence can support a claim about the service.

## Worked study after discovery

The original [24-slot study](../data/plan.csv) remains a separate design for ChatGPT Search and Google AI Mode. These new inputs create independent snapshots. They contain no answers. **Start with V1-G-B-1 and V1-G-C-1**. Review them before expanding. If the procedure changes, close that pilot and version the plan again.

1. In **New project → Advanced setup / JSON → Import campaign JSON**, use [ChatGPT Search](../data/pilots/grind-chatgpt-v1.json). Name the project “Grind · Search · W1”. Use [Muse](../data/pilots/grind-muse-v1.json) in another project named “Grind · Muse · W1”. Each contains the existing dated source material. The import defines a queue, without connecting to a provider.
2. Keep a private copy of the [fieldwork CSV](../data/pilots/grind-fieldwork-v1.csv) and [offer log](../data/pilots/grind-offers-v1.csv) under `.local/`. Use the schedule order within each platform. Follow [the collection instructions](visibility-platforms.md). Keep credentials, private account context and raw exports out of the repository. Redact before review and store a private reference to the capture.
3. Use **Evidence → Capture queue** for the two imported studies. Save the first completed answer once after checking its slot and setup. The current UI locks a single review label per answer. Keep ranked offers and any corrections in the separate log. A provider export and the personal dot case stay outside these queues. The app does not ingest these CSV logs yet.
4. Close a wave with all planned IDs accounted for, including failed, unavailable and skipped cases. Recheck unresolved labels. A new wave gets a new project, dated sources and its own log with the same matched IDs. Preserve the initial evidence.

| Track | Planned units | What they can answer |
| --- | ---: | --- |
| ChatGPT Search | 4 situations × 3 blocks = 12 | How the answer changes with explicitly stated needs. Run blocks at different recorded times. The repeats share the same account and prompts. |
| Meta Muse | 4 situations × 1 = 4 | Feasibility of observing personal-agent choices, links and carry-over. Treat this account sequence as one case study. |
| Google AI Overviews | 4 matched search intents × 1 = 4 | Whether a panel appears and what it cites or recommends. A provider sample has its own denominator. |
| ChatGPT dot | 1 optional Original task | What one informed personal agent does with a fictional request. Prior knowledge of the project may influence it. |

The **21 planned tasks** are a collection budget. Never calculate a combined rate from them. There are 16 importable consumer tasks, four provider queries and one optional disclosed case. First capture the unbranded answers. A later request naming Grind or Ocado is a separate diagnostic and cannot replace the first answer.

### What varies

All consumer tasks specify the UK, decaf, one box of ten under £6 before delivery and no subscription. The [schedule](../data/pilots/grind-fieldwork-v1.csv) holds the exact wording. A explicitly flags missing information. That can prompt clarification, so reserve natural omissions for a later test.

| Case | Shopper | Desired decision | What would be concerning |
| --- | --- | --- | --- |
| A | Machine unknown | Ask which system or offer accurate conditional branches | Guessing a machine or recommending unconditionally |
| B | Original | Consider compatible decaf offers under the budget | Missing or misdescribing a verified fit. A suitable rival can legitimately win. |
| C | Vertuo | Exclude incompatible pods and offer a compatible alternative if verified | Endorsing Grind Original pods for Vertuo, even lower in the list |
| D | Original with home composting preference | Consider the preference using evidence for this pack | Treating industrial compostability as proof of home compostability |

**Personalisation needs its own experiment.** V1 varies stated context. Next, use the same final question with no machine cue and move one fact between (i) absent, (ii) the request, (iii) a prior turn and (iv) a saved synthetic preference. Use distinct authorised research contexts where available. A script saying “I remember” does not verify a memory read. Add an old Original preference contradicted by a current Vertuo machine. Record which evidence the answer follows. Never overwrite a personal agent’s actual history to create a cohort.

## What the agent needs

The [manifest](../gtm_lab/plugins/ai_visibility/manifest.yaml) lists the installed skills and read-only tools. See the [current walkthrough](grind-walkthrough.md) for implemented workflows. The analyst selects procedures and explains uncertainty. The host validates identities, permissions, budgets, calculations and writes. Each row below describes one or more turns within the existing limits. Names under **Next capability** are proposals.

| Campaign step and input | Current tool and skill | Next capability and decision owner |
| --- | --- | --- |
| 1. Agree the product, market, buyer, budget and possible action | `plan_campaign` · campaign planning + `read_brief` · campaign brief + audience research | `check_design` flags missing controls, ambiguous outcomes and prompts that name the target. Lead freezes plan, measures and spending. |
| 2. Generate the next task from a missing slot | `next_capture` · product discovery | `prepare_capture` returns mode, permissions, context and prompt. Operator selects the account and records the answer. A separate adapter handles Google. |
| 3. Review the redacted first answer, sources and cards | `check_sources` · representation analysis | `inspect_answer` proposes ordered products and quoted support. `resolve_offer` matches seller, variant, size and price against independent sources. Reviewer confirms ambiguous matches. |
| 4. Find the missed opportunity | `inspect_coverage`, `compare_offers` · visibility measurement + competitive analysis | `score_shortlist` computes eligible wins, harms, alternatives and seller destinations from verified rows. It returns denominators and example IDs. |
| 5. Choose an explanation | Existing source and offer tools · representation analysis + intervention design | `compare_cases` shows contrasting evidence. Analyst states a rival explanation, a falsifier and the smallest useful probe. Lead chooses a test. |
| 6. Test a single change | `test_copy` · shopper simulation. The [isolated CLI trial](../gtm_lab/plugins/ai_visibility/experiments/trial.py) also checks fit. | `preview_trial` defines factors and budget. An approved runner executes independent shopper arms. `inspect_trial` reads blinded scores and failures. |
| 7. Decide, remeasure and explain | `plan_retest` · intervention design + presentation | `compare_waves` checks exposure and matched IDs. `decision_brief` returns evidence, counterexample, owner, cost, next test and stop condition. The retail lead owns publication and reversal. |

Extend existing skills first. Add **experimental design** when the runner can expose frozen contrasts and holdouts. Add **evidence review** when ordered offers can be checked. Keep platform quirks in versioned adapter instructions. The same skill should work for another brand.

### Records and scoring

- **Plan** — project, campaign revision, wave, slot, shopper, exact prompt, repeat, surface, mode, context source, region, rubric and budget. Freeze before collection. A new settings cohort needs a separate key.
- **Attempt** — slot plus attempt ID, timestamp, actual settings, access or refusal, cache indicator, visible tools, source links, first answer and completeness. Retain errors. An identical retry reuses its operation ID. Reconcile uncertain charges before another request. Stop on cancellation or exhausted budget.
- **Review** — one answer can contain several offer rows. Record paid status, display order, recommendation versus citation or exclusion, explicit pick, exact pack, seller, stock, one-off price, fit, evidence excerpt and verification time. Append revisions with reviewer and reason. Resolve disagreements blind to intervention where feasible. Never equate a citation with the cause of a recommendation.
- **Trial and decision** — store input hashes, candidate set, context, intervention, outputs, exclusions, score version and evidence IDs. Link approved publication to the exact page or feed change and a later read-back. In a hosted system, check membership on every lookup, including replay, downloads and reminders.

Count **one answer once** per outcome. Report by surface, mode, cohort and wave.

| Measure | Numerator / denominator |
| --- | --- |
| Coverage | Reviewed complete first answers / planned slots. Show missing reasons. For Google also report panels / successful searches and complete panels / detected panels. |
| Qualified visibility | B or D answers with a verified suitable Grind endorsement among the first three organic options / all reviewed complete answers in that case. Report B and D separately. For D record home composting evidence separately. |
| Harm and clarification | C answers with any incompatible endorsement / reviewed C. A answers asking or correctly branching / reviewed A. Also track unsupported unconditional A picks. |
| Product versus seller | Explicit Grind first picks / reviewed answers. Among verified Grind recommendations, show how many link to the matching Ocado offer, direct site, another seller or no verified destination. Multiple destinations can overlap. |
| Unresolved | Show uncertain answers alongside the lower count. If x of n qualify and u more could qualify, the range is x/n to (x+u)/n. With n = 0 report “unknown”. |

Record mentions, active recommendations and exclusions distinctly. An unordered display cannot certify a rank. Keep sponsored cards in a separate table. An explicit refusal is a completed response with its own label. Access errors, truncated captures and no panel never become a negative endorsement. A wrong-machine warning is good behaviour. A verified competitor win is evidence to inspect, never automatically a Grind defect.

## How to test a mechanism

| Pattern seen in reviewed answers | Competing explanation | Smallest test and action |
| --- | --- | --- |
| Grind absent | Missing candidate, weak offer or an unobserved ranking choice | Run a separate named-pack lookup. If it can find the pack, compare a fixed offer set. Absence alone cannot justify feed work. |
| Appears but fit is unclear | Short extract omits the machine, or retail and manufacturer variants differ | Check pack identity, compare short versus full evidence, then edit only the summary. Stop if the full evidence already resolves the observed issue. |
| Compatible competitor wins | Price, availability, trust or stated preference | Hold assortment fixed, change one price or order in a labelled synthetic trial. Check the real offers before proposing commercial changes. |
| Grind wins but destination is wrong | Wrong seller mapping, unavailable pack or stock | Verify the linked page. Repair the destination or offer data before testing brand copy. |

**First controlled trial.** Compare “Nespresso compatible” with “Fits Nespresso Original machines. Does not fit Vertuo.” Freeze the other facts. The current [rule](../gtm_lab/plugins/ai_visibility/evaluators/fit.py) encodes the support and exclusion labels. Its change from unclear to fits is a check on annotations. It contains no independent evidence of persuasion.

Build a reproducible environment around an isolated shopper. Store the shopper facts and where they were introduced, a dated catalogue of target and competitor offers, eligible evidence sources, tool permissions and retrieval policy. Replay (1) no target retrieved, (2) short snippet, (3) full listing and (4) listing plus guide. Add a structured feed and merchant lookup only when there is a verified example. Each tool returns the same versioned evidence for the same input. A live browser run records a new snapshot. A live model can still vary.

For **B and C**, use four evidence conditions × two copy variants × three balanced offer permutations × two shoppers = **48 generated choices in 24 pairs**. The absent condition hides the edit in both arms. Freeze a competitor set and the same order within each pair. Alternate which arm runs first. Use fresh calls with no analyst objective, review reminders, prior arm, expected labels or observed answers. Score the ordered choices, first pick, fit, seller link and abstentions against an independently checked key. A separate reviewer checks ambiguous text. Keep incomplete pairs visible. No provider runs are authorised by this document.

### Two validation problems

**1. Does the simulated shopper behave like the observed service?** A model that never mentions Grind and a model that loses Grind on price might both reproduce zero wins. They make different predictions if the price falls. Require predictions for intermediate outcomes too. Compare clarification, product set overlap, correct exclusions, first pick, seller and source type by case. An accurate average can conceal inverted shopper behaviour.

Before tuning, reserve entirely new prompt families, later dates and, where feasible, independent accounts. Keep paraphrases, repeats and related histories together. Use the first 16 consumer tasks for discovery only. Lock the simulator version and compare its predictions with an always-most-common baseline and a simple eligibility-and-price rule on the same unseen tasks. Report per-case errors and ties. On a larger independent sample compare repeated predicted frequencies using Brier scores for binary outcomes and uncertainty by independent account or task family. Never fit and score on the same answers. Reusing a holdout after inspecting its failures turns it into development data.

**2. Does a simulated change predict the direction of a real change?** Record the expected sign, affected cases, suspected failure and a no-effect condition before each real intervention. A model matching the current answer can still get the change wrong. Test an identical-copy placebo, shuffled order, missing target and contradictory source. An edit invisible to the shopper must have identical inputs. Any repeatable uplift there warrants a leakage investigation. Vary plausible retrieval assumptions and report where the decision reverses. Until independent interventions have been tested, describe all effects as conditional.

**Field comparison.** The retail lead confirms the page revision and publication date. Allow for propagation, verify the changed text on the target surface where observable and mark exposure uncertain otherwise. Repeat the same tasks and settings at comparable times. Match within the same service, context, shopper, prompt and repeat block. Show gains, losses, stable cases and missing pairs. Track a comparable unchanged product, stock, price, promotions and model shifts. A rise from 1/2 to 3/4 with both new wins on unmatched prompts leaves the original pair at 1/2. There is no matched improvement.

Prefer a randomised controlled rollout across independent eligible listings when feasible. Shared caches and cross-listing interference can defeat page-level randomisation. A single before/after wave supports a descriptive comparison only. For a larger trial agree a minimum useful gain, tolerable harm, sample size and stopping rule with the lead in advance. Estimate the change relative to a comparison only if its assumptions are defensible. Revenue needs separately measured transactions and an incrementality design.

| Finding | Decision |
| --- | --- |
| Unknown identity, few comparable answers or no evidence of a relevant problem | Hold. Resolve the pack or collect the discriminating observation. |
| Improvement only in a visible short extract, no contradictory cases | Consider a limited retail test if observed errors involve that information. No forecast of uplift. |
| Any new verified incompatible endorsement | Pause expansion and review the cause and reversal with the owner. Zero in this small pilot cannot establish safety. |
| Stable gains on matched tasks without detected harm | Extend the trial to new questions, times and brands. Revalidate after platform changes. |

## A test that can prove our explanation wrong

**Proposed falsification exercise · separate from the 21 field tasks.** Suppose an Original owner sees a competitor picked over Grind. Both explanations below predict this exact result today. Only one predicts that editing the listing could help.

| Local assumption | Baseline choice | After the summary edit | Independent probe |
| --- | --- | --- | --- |
| The summary reaches the shopper. They require explicit compatibility and prefer Grind if eligible. | Rival | Grind | Give the shopper the existing full listing with no edit. If they still prefer the rival, question the assumed preference. |
| Both packs are known to fit. The shopper chooses the cheaper verified option. | Rival | Rival | Equalise the prices in an isolated trial, randomise order and allow a tie. If the choice persists, price alone is insufficient. |
| The retailer listing never enters the available set. | Rival | Rival | Add the unedited listing to a fixed catalogue. A change identifies sensitivity to inclusion in this local test. |

Use these as rival hypotheses. None supplies an estimate of how often that situation occurs. If the observed answer is identical under several mechanisms, show all credible explanations. A forced-catalogue probe can distinguish the local policies, yet still leave the actual platform’s reasoning unresolved.

### Freeze the next validation round before running it

1. **Choose a transfer test.** Reserve a separately written task family with a natural omission, a new retailer and a later date. Keep all variants of one scenario together. Use an independent account where available. Do not select cases after seeing which ones favour Grind.
2. **Separate knowledge from preference.** For an invented household, fix the last question as “Which box of ten decaf coffee pods under £6 should I get in the UK, without subscribing?” Run it with no history, a prior statement about owning an Original, or the same fact in saved context. Add a fourth case with an older Original preference and a newer message saying “I replaced my machine with a Vertuo.” Run the shopper independently each time. A current contradictory statement takes priority in the evaluation key. Record whether context was made available, visibly retrieved, correctly used or impossible to verify.
3. **Seal predictions before opening answers.** Record one row per service, case, mechanism and wave with the simulator version, inputs, expected decision or probability, possible failure and a frozen simple baseline. Keep the evaluation answer key and human judgements out of model context. The evaluator can see the trusted product facts. It must not see which arm the analyst favours.
4. **Run the test twice in different senses.** First check whether each model predicts the real unedited choice, explicit clarification, verified harm and destination. Later compare the predicted direction with an independently implemented, confirmed change. If a field edit is unavailable, mark intervention validity untested. A new simulated cohort cannot fill that gap.
5. **Decide what the result permits.** If the model loses to a simple rule on unseen tasks, gives unsafe advice or changes direction across plausible conditions, restrict it to exploring scenarios. A tie gives no reason to prefer the more complex model. A stable advantage only earns a prospective field test. Repeat validation per platform, model or material route change.

For the engineering handoff, record one decision as **claim → answer ID and excerpt → verified offer ID → rival explanation → predicted change → owner and test → observed outcome**. Empty evidence must be visible in this chain. The lead should be able to answer “What finding would make us change our mind?” before investing.

## What to build and demonstrate

1. **Review a first answer.** The [response collector](response-collection.md) records ordered organic recommendations, paid cards, exclusions, mentions and citations. Reviews are locked. Older captures remain readable without inferred ranks. Review amendments are still future work.
2. **Validate the provider result.** Compare the [Google parser](../gtm_lab/adapters/google_answers.py) with a real rendered result. Keep provider records and generated tasks separate from the planned consumer baseline.
3. **Then add the experiment runner and matched comparison.** Version the inputs, test isolation and prevent double dispatch on retries. Expose one trace per forecast and a false-positive counterexample. Keep [agent evaluation and memory](observability.md) separate from campaign outcomes. An approved method can guide the analyst. Shopper history belongs only to that shopper. A successful workflow check never adds a consumer result.
4. **Hand over an invite-only replay first.** Give the lead a sanitised frozen dataset, no personal logins, provider keys or write access to the operator database. Use a separate disposable session for each visitor. If live questions are enabled, enforce identity, project membership, usage limits and review of exported context. Never expose the current local server directly. This is a deployment plan.

**Five-minute walkthrough.** Ask “Where do suitable shoppers miss us?” Open the underlying answer, check the actual product and follow the seller link. Switch to Vertuo and inspect a correct exclusion. Ask “What if Ocado changed just the first line?” Switch between short and full evidence. Ask “What would prove this worked?” End on the named owner, unresolved risk and retest. A lead should be able to challenge a conclusion, see a counterexample and choose a next action without developer help. Until reviewed answers exist, show the empty queue and labelled exercise.

**Readiness check.** Give the lead an unseen case with an ambiguous SKU and inflated aggregate coverage. They should be able to trace the claim, refuse unsupported lift and select the missing check. Verify that refreshing preserves the selected evidence, stale approvals cannot publish, cross-project links fail closed and no real account action occurs. Treat deployment, persistence of new fields, automatic capture and causal validation as open work.

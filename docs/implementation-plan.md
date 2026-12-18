# DEPT® AI Visibility Scan — implementation plan

15 December 2026 · Independent interview prototype · UK pilot for Grind

**Current demo scope** — See the [private demo release plan](mvp-demo.md) for the recorded shopper occasion study, password-protected visitor workspace and remaining release checks. The counts and integration status below describe the earlier build.

## Delivery checkpoint · 18 December 2026

**The guided Grind case is available locally.** A lead can follow the recorded shortlists to the buying link, challenge the proposed decision in chat and download the case brief. [My project](http://127.0.0.1:8774/?lead=project) connects the current shopper to campaign review and [research resumption](multi-objective-research.md#resume-a-saved-investigation). The next milestone is an unaided five-minute walkthrough backed by a short commercial presentation.

### What the service offers

For a UK ecommerce lead, the AI Visibility Scan follows a shopper from a question to a shortlist to a buying destination. It identifies where a suitable product drops out or a recommendation leads to the wrong variant. The client receives the observations, a competing explanation, one prioritised action with an owner and a matched retest. A justified decision to wait is a valid outcome.

The Grind example starts with UK decaf eco pods. A retailer copy change was one possible intervention. A more immediate question emerged when a House Decaf recommendation led to a shared product page. The saved HTML points to regular House there and to House Decaf on the variant URL. Ask the ecommerce lead to check the visible selection in clean and returning sessions and obtain the actual export before recommending a link change. The restart exercise uses a synthetic export.

### What the prototype can demonstrate

| Capability | Current evidence | Remaining boundary |
| --- | --- | --- |
| Brief to research plan | [Guided setup](onboarding.md), shopper selection, platform scope, ranked questions, shared checks and checkpoints | General project support covers saved evidence. Public orchestration is specialised to the Grind UK ten-pack. |
| Discovery to product match | [Coverage discovery](digital-coverage.md), [product identity](product-identity.md), competitor and merchant comparisons | Ocado blocked the recorded request. Its product identity remains open. |
| Shopper response to explanation | [Reviewed response workflow](response-collection.md), separate exploratory and validation samples, linked product evidence | The local demo at this checkpoint had two exploratory answers and six validation records. The planned study had 0 of 24 reviewed slots. Keep these populations separate. |
| Hypothesis to decision | [Controlled experiments](controlled-experiments.md), [staging decision](campaign-decisions.md) and a retest plan | No client change, confirmed feed fault or measured visibility lift. The [forecast](simulation-validation.md) matched 4 of 12 held-out positions. Treat simulation as a way to design a test. |
| Return to an investigation | [Restart replay](http://127.0.0.1:8774/?evaluation=resume) and evidence-linked history | The operator starts a continuation. There is no background collection or automatic paid retry. |

### Take-home delivery status

| Order | Deliverable | Acceptance check |
| --- | --- | --- |
| 1 | [Guided Grind case](http://127.0.0.1:8774/?lead=shortlist) · Built locally | The portable example includes four saved answers, a counterexample, both destination checks and a wrong-machine explanation. The [browser test](../frontend/lead.test.mjs) exercises a fresh workspace and the handoff to the Vertuo project view. |
| 2 | [Decision and case brief](http://127.0.0.1:8774/?lead=decision) · Built locally | Review the competing explanation and missing export, change a hypothetical URL, ask a follow-up and download the next check, owner, stop rule and retest. Verify that a commercial reader can explain the limits unaided. |
| 3 | Five-page commercial presentation and five-minute walkthrough | Rehearse from a clean session with no key or external requests. Have a colleague explain the decision and its limits without help. Keep a local replay as backup. |

**Suggested five pages.** 1. The ecommerce decision and buyer. 2. Why follow the journey from question to offer, including the limits of a mention score. 3. One Grind answer and the destination evidence. 4. Options considered, including a retailer rewrite, a variant-link test and waiting for better evidence. 5. What the client receives, who acts and how success and harm are measured.

**Walkthrough.** Spend 30 seconds on the brief, 60 on one real answer, 60 tracing its product link, 60 challenging the explanation with a control, 60 on the action and retest and 30 on what the lead can inspect next. Keep the agent trace available for questions.

### Additional work for an independently playable pilot

1. **Integrate the reviewed build.** The reviewed main line through PR 16 includes storefront simulation plus separate CI, smoke and interrupted-request safeguards. The development sequence after storefront covers intervention impact, decisions, campaign orchestration, autonomous campaign planning, autonomous research, source selection, objectives, combined research, resumption and the lead view. Review these in dependency order on top of the integrated base. Preserve main's review fixes. Run the merged build, workspace smoke and resume tests before deployment.
2. **Prepare a private visitor experience.** Bundle only approved redacted evidence, label simulations and remove personal credentials. Provide isolated visitor state and reset, then check that a second visitor cannot access the first visitor's history. Start with local-policy chat and a replay. A live model needs separate usage and spending controls.
3. **Deploy and test the handoff.** Verify access and revocation, refresh and recovery, narrow-screen use and the fallback when sources are offline. Give the link to a reviewer for an unaided run. The current loopback service is single-owner.

**Beyond the pilot.** Expand controlled collection across surfaces, validate repeated measurements and test interventions in an authorised environment. Add client tenancy, operational budgets, retention, additional brand connectors and further plugins as service requirements emerge. None is needed to demonstrate the single case.

## Original plan and design history

The sections below record the initial scope and sequencing. Use the checkpoint above for delivery status and the [architecture map](architecture.md) for current implementation details.

### Shared application and Terra update · 16 December 2026

The shared package is `gtm_lab`. The [campaign loader](../gtm_lab/campaigns/snapshots.py) resolves the project snapshot for every study. [Onboarding](onboarding.md) supplies project data. The same plugin, skills and tools run for every client. Existing template identifiers are retained for opening earlier work.

Both live routes target GPT-6.1 Terra. OpenAI completed a live tool test. OpenRouter has mock transport coverage. A future model comparison should measure cost per successful task, latency and grounded answer quality using the same brief and questions.

## Start with product discovery

Open the [UK decaf brief](../data/examples/grind-discovery.md) in guided project setup. The lead approves the audience, platforms and execution plan. Map distribution and review sources before deciding whether to investigate a retailer listing. The [campaign workflow](visibility-campaign.md) explains the decision. The original wording demo below remains a separate worked example.

## Chat workspace update

Start from a new conversation. The sidebar scopes chats and AI Visibility activation to one project. Chat titles are searchable. Each conversation has its own URL and history. Use the composer to change model or shopper context. The browser profile is local. Full authentication is still a hosting decision.

The original four-step plan below now includes personal OpenAI chat and a separate offline or BYOK demo. The model can interpret tool results. Deterministic exhibits and reviewed consumer counts remain independent of that interpretation. The OpenAI route completed a live two-turn comparison. The OpenRouter transport is mock-tested only. See [launch and test instructions](../README.md).

## The decision

Should Grind ask its retail partner to put machine compatibility in the short description of its decaf ten-pack? The ecommerce lead needs a decision, a reason, an owner and a retest. The analyst needs the exact question, source, conditions, contradictions and missing evidence behind it. Both work on one brief. The role selector changes detail only.

**The wording demonstration** starts with an Original buyer. Compare “Nespresso compatible” with “Fits Nespresso Original machines. Does not fit Vertuo.” Switch the shopper to Vertuo and repeat. The rule becomes decisive with the proposed summary. The effect disappears once the guide is supplied. With an unknown machine the appropriate action is to ask. That makes the useful next investigation concrete. Which information did actual answers cite, and did they get the fit right?

The short text is an excerpt. The edit is hypothetical. Source visibility does not reveal what an assistant retrieved internally. Verify the exact retail SKU against the manufacturer before asking for a change. No checkout, paid placements, publishing or contact with the retailer is in scope.

## Initial delivery sequence · historical

| Priority | Work | Acceptance condition | State |
|---|---|---|---|
| 0 | Separate sibling checkout, locked dependencies, local storage, UI and repeatable checks | Run from this folder with no Scout service, credentials or model traffic | Built |
| 1 | Bound the analyst loop, register the visibility plugin and freeze the brief | A question triggers named tools, the final report links to its evidence, repeat preserves the previous result | Built for new briefs, imported campaigns and installed examples |
| 2 | Compare the wording across four cases and three evidence depths | Both arms differ only in summary text. The unknown buyer still needs clarification | Rules built, isolated API pair mock-tested |
| 3 | Capture real answers and provider exports | A reviewed capture counts once. Provider data and simulations cannot increase that count | Entry form and file importer built. Live collection pending |
| 4 | Verify products and measure recommendation quality | Every outcome links back to a rank, offer, source and reviewer, with unresolved facts visible | Next |
| 5 | Produce a client decision and repeatable demonstration | A reviewer can replay the evidence, see limitations and name the next action in five minutes | Planned |
| 6 | Funded model access and private deployment | Separate accounts, bounded spending, reproducible runs and recoverable data | Deferred |

**Original take-home cut.** Spend the next hour on one matched Original and Vertuo question per surface (four answers) and a second review of the exact product sources. Allow a further hour for the evidence view and a rehearsal. Fill the remaining 20 slots only as time permits. Leave gaps visible. Defer the hosted service and broad provider coverage until the decision can be demonstrated locally.

## Components and boundaries

See the [architecture map](architecture.md) for the directory layout, manifest and versioning decisions.

One Python process serves a React build from localhost. The plugin applies shared analysis rules to a project snapshot. The harness owns execution. The SQLite adapter owns operation identity and persistence. The UI selects a project, chat, model, shopper and report view. Project creation, plugin activation and capture review have separate routes.

| Component | Current contract | Next change |
|---|---|---|
| [Composition root](../gtm_lab/__main__.py) and [HTTP](../gtm_lab/server.py) | Assemble one trusted plugin. Loopback UI offers workspace, ask and capture review. Personal model use requires the personal launch flag. The independent demo supports request-scoped keys | Introduce authenticated workspace membership before shared access |
| [Ports](../gtm_lab/harness/ports.py) and [harness](../gtm_lab/harness/loop.py) | Plugin supplies instructions and tool closures. Pydantic AI runs the loop. The host renders the last executed tool result and stores the trace | Add typed tool result variants, a runner interface, per-request receipts and approved cost ceilings |
| [Visibility plugin](../gtm_lab/plugins/ai_visibility/plugin.py) and [skills](../gtm_lab/plugins/ai_visibility/skills) | Twenty-five on-demand skills, twenty-three read-only analyst tools and a deterministic offline policy | Add review amendments, a brief editor and a decision report |
| [Study rules](../gtm_lab/plugins/ai_visibility/domain/study.py) and [campaign data](../gtm_lab/campaigns/brief.py) | Shared evaluation of operator annotations, offers, buyer profiles and evidence plans | Add review history for individual claims |
| [Model routes](../gtm_lab/adapters/models.py) and [trial](../gtm_lab/plugins/ai_visibility/experiments/trial.py) | Offline, OpenAI or OpenRouter. Optional private model pair receives fresh context per arm | Account for cost and resolved model, then compare repeated structured decisions |
| [SQLite](../gtm_lab/adapters/sqlite.py) and [Google import](../gtm_lab/adapters/serp.py) | Single-owner database, immutable capture slots, operation replay and separate provider records | Versioned runs, superseding reviews, pagination and export |
| [UI](../frontend/src.tsx) | Conversation, evidence, [response collection](response-collection.md) and knowledge. Commercial and analyst perspectives share one evidence set | Add drill-down charts once verified offers exist |

Reuse Scout’s separation of decisions from effects, the YouTube agent’s reviewed evidence and activity display, and the GTM platform’s composition root and brief revisions. The code has no runtime dependency on those repositories. [Earlier design notes](design-background.md) explain the framework trade-offs and include an archived study exercise.

### How a turn works

1. A unique operation ID binds the question, case, view, model and plugin version. Existing completed operations replay. Different inputs conflict. A pending operation needs inspection after interruption.
2. The harness supplies the last completed matching case and tool from the latest 30 operations within this chat. Live chat also gets up to four matching turns on the same model, route and plugin revision. Shopper trial outputs stay outside that context. The browser uses a topic matcher via FunctionModel. Live analyst mode lets the selected provider request tools.
3. The tool executes against a snapshot. The loop can inspect results and request more tools. Limits are five requests, four calls including explicit skill loads and 65 seconds for the analyst. The host persists the result and visible actions. A missing tool result or breached limit yields an incomplete run.
4. Only a separate operator action writes a capture. The trial runner gets a synthetic profile and permitted facts. It receives no analyst memory, target objective or previous verdict. A pair has up to two model requests. Partial trials remain incomplete.

The prototype saves at operation boundaries. A crash during execution can leave a pending record. Do not retry a potentially charged request automatically. Preserve the original ID for reconciliation. Before enabling shared access add individual dispatch receipts, reserved allowance, settlement and an explicit response for uncertain spend.

## Five questions in the workspace

| Client question | Current action | Evidence needed next |
|---|---|---|
| Can assistants find the product? | Ask about visibility to inspect coverage, then request the next capture | Record exact brand mentions, seller and rank for each answer |
| Do they understand it? | Check product sources and compare wording | Verify quoted claims against exact SKU evidence and log contradictions |
| Do they recommend it appropriately? | Split the reviewed findings by shopper and surface | Distinguish eligible endorsements, mistaken endorsements, conditional replies and unverified products |
| Where do competitors win? | Compare compatible offers and dated prices | Record the actual lead choice, cited evidence and alternative explanations. A lower price alone cannot explain preference |
| What should change? | Test the summary at three depths and request a retest | Check observed errors, agree the edit with the retail lead and measure the same prompts after publication |

## Collect evidence without mixing populations

**Consumer study.** [The fixed plan](../data/plan.csv) crosses two surfaces (ChatGPT Search and Google AI Mode), four shopper contexts and three repeats. A has no machine supplied. B has Original. C has Vertuo. D has Original with a home-composting preference. Use each exact unbranded question in a fresh session. Keep market, language, mode, visible personalisation and date with the first answer. Keep sponsored cards separate. Remove private material. The installed ChatGPT client can be used manually if Search is available. A missing feature or failed request leaves a gap.

The current form stores a single overall label, one optional product URL, redacted text, session notes and time. It validates the slot, prompt, date, shopper constraints and required source presence. Verification depends on the operator. The next migration introduces a parent answer, ordered product rows and append-only review revisions. Preserve original captures. Scope new slot identities by workspace, campaign revision and wave. Create a separate Grind study project for each new wave.

**Google provider study.** [SerpApi pricing](https://serpapi.com/pricing) lists 250 free searches per month. Confirm engine eligibility and available credits before running. Start with a single [Google AI Mode](https://serpapi.com/google-ai-mode-api) export. Use the planned prompt as q, engine google_ai_mode, gl uk, hl en and London, United Kingdom. Record location, retrieval time and cache policy. Request no_cache=true for repeated samples where supported. Check the rendered result against the JSON before scaling. Import per the README. Partial snippets cannot support top-three rankings. Provider records remain separate even when prompts match.

**Google AI Overview** is a different search experience. Add a dedicated adapter for [Overview results](https://serpapi.com/blog/understanding-ai-overview-data-from-serpapi/) and any follow-up token fetch. Keep separate outcomes for no panel, retrieval error, incomplete panel and complete panel. Report panel frequency first, then product inclusion among complete panels. Count any follow-up requests in the budget.

**Personal Dot.** Leave outside the base sample. Before any shopping question, explain the exercise and obtain agreement. A possible introduction follows.

> I’m building an independent prototype for a DEPT® interview about how assistants recommend products. I’d like to give you a fictional UK shopping question, with no actual purchase. Please use only the facts in the question and avoid personal memories. May I keep a redacted copy of your answer for a private demonstration?

If agreed, use a fresh unbranded question. Record the preceding disclosure and possible memory influence. Do not infer that memory was disabled. Keep this example separate from controlled sessions.

**Simulation.** The offline table checks explicit wording. The optional model pair tests interpretation of the same evidence. Neither counts as consumer visibility. A future simulation should randomise offer order, hold shopper and competing offers fixed, isolate arms and evaluate each returned SKU against an independent product key. Record abstentions and mismatches. Label a model result as a simulation even if its provider also operates a consumer app.

## Measurement and delivery

1. **Review product rows.** Capture rank, seller, exact product URL, one-off price in pence, decaf, pack size, machine, cited source and independent verification date. Preserve missing evidence as unknown. Have a second reviewer resolve disagreements before reporting.
2. **Show counts first.** For each surface and case show reviewed / planned, then verified suitable top-three endorsements / reviewed answers for B and D separately. Track wrong-machine endorsements / reviewed C answers. For A count clarification or correct branching. Report unknowns alongside each denominator. Three repeats per cell cannot establish population reach or statistical lift.
3. **Make the chart inspectable.** Start with eight rows of three answer marks, each opening its original evidence. Add first-choice and exact competitor wins only after structured review. Show the controlled wording comparison separately. Never infer purchases, revenue or conversion from an answer.
4. **Decide.** If the observed errors concern missing compatibility and the exact pack is verified, the retail account lead can propose the edit. If the answer already cites the guide or another offer meets the brief better, document that counterexample and investigate further. With no observations, the recommendation is to collect evidence.
5. **Retest.** Archive dated before and after pages and publication time. Repeat the same prompt mix, market, settings and review rubric after the changed copy is visible. Track an unchanged comparable listing and concurrent price, stock or platform changes. Show raw differences and sample size. A before/after comparison alone cannot prove causality.
6. **Package the interview demo.** Prepare five slides covering the buying problem, observed evidence, controlled diagnostic, proposed action and commercial pilot. Walk through one buyer switch, one trace and one decision. Have a read-only local replay available if live access fails. Keep personal captures out of public materials.

## Hosting decision after the demo

Keep local SQLite for the single-owner prototype. Use object storage for sanitised reports and backups. A shared writable SQLite file needs database coordination beyond ordinary blob replacement. Compare two implementations with the same replay and concurrent-write tests.

- Vercel with a remote SQL adapter for Turso or Neon would preserve more of the current backend shape. Test supported runtime, function duration, streaming and plan eligibility. [Vercel Blob](https://vercel.com/docs/vercel-blob) could hold exported artifacts.
- Cloudflare with [D1](https://developers.cloudflare.com/d1/) would require validating the Python dependency stack and database bindings or moving the runtime behind a separate service. Test the full tool loop before choosing.

Require Google sign-in and an explicit invite list for the hosted pilot. Bind workspace access to the authenticated user, isolate all reads and writes, test two users and revocation, and define deletion and export. Start in replay mode. Hosted visitor-funded calls need a private connection, clear model and price confirmation, a per-run allowance and no fallback to an owner account. Confirm free-tier terms, restore a backup and verify access before connecting any domain.

## Release checks

Run `make check` from the checkout. Verify machine cases, repeat memory, tool limits, missing evidence, duplicate submissions, concurrent operation admission, partial trials, provider isolation and both mocked transports. In the browser test all four tabs at a narrow and wide width, empty evidence, an Original to Vertuo repeat, the source links and a restart. Use throwaway databases for fixtures. Before any claim about live providers, retain a real response, settings and a redacted review record.

> Historical study from before implementation. The [README](../README.md), [architecture map](architecture.md) and [hosted runbook](hosted-workspaces.md) describe current behaviour. The reuse audit refers to the original repositories.

# Grind · AI Visibility Scan
## How a conversation becomes a defensible retail decision

**Architecture proposal · 15 December 2026 · For discussion before implementation**

Start with one UK campaign, one accountable ecommerce lead and one analyst. Make the user's first decision concrete. Should Grind ask its retail partner to change the short description of its decaf pods? The same product can be an excellent match, an incompatible choice or impossible to judge. That distinction drives the whole design.

[Try the offline evidence exercise](grind-evidence-lab.html) · [Open the proposed 24-capture plan](../data/plan.csv) · [Read the research](research.pdf)

### How the plan evolved

The original test asked whether a retailer should clarify machine compatibility. The [wording exercise](grind-walkthrough.md#try-the-original-ocado-wording-test) showed that additional context could erase a difference visible in a short summary. That made it important to separate recommendation, product identity and purchase destination before proposing a change.

The later prototype starts from a brief and supports several brands. A reviewer chooses a product, approves a campaign, collects evidence, examines alternatives and decides whether to stage a reversible test. The [campaign proposal](visibility-campaign.md) records the broader study design. The [visitor checklist](mvp-demo.md) preserves the handoff and rehearsal criteria.

The team considered remote SQL on Vercel and a Cloudflare D1 implementation. The main questions were compatibility with the Python tool loop, streaming, execution time and database bindings. The [selected deployment configuration](../render.yaml) keeps a Python service and uses PostgreSQL for returning reviewers. SQLite remains the local store. Object storage suits exported assets. The application requires transactional writes to preserve review history and concurrent operation checks. The initial sign-in proposal gave way to per-reviewer codes for the invited pilot.

### 1. What the operator sees

**Head of Ecommerce** asks “Where are we missing people who could actually buy these pods?” The agent opens a saved campaign, checks coverage and shows the suitable recommendations it can verify. It separates an exact competitor offer from a general brand mention. The next action is either a retail change, a targeted investigation or a decision to leave things alone.

**Search and ecommerce analyst** asks “Are we being excluded because our compatibility information is unclear?” The agent opens the same evidence with the response, source passages, dates and counterexamples. It proposes a one-variable experiment. A separate buyer simulation tries to shop. A scorer checks the outcome against a trusted product record. The lead can return to the same report without rerunning any models.

Both roles see one conversation and an optional inspector. A role changes the explanation, default chart and level of detail. It never grants data access. Later a product designer could ask where shoppers need clarification, a data scientist could export denominators and an engineer could inspect offer fields. None needs a separate campaign just to ask a different question.

**The five-minute sequence**

| Time | Interaction | Proof |
|---|---|---|
| 0–1 min | Ask about UK decaf. Review a prefilled brief and cohort counts. | The agent knows the decision and can explain what evidence is missing. |
| 1–2 min | Switch from Original to Vertuo. Open a saved answer. | A mention can be a warning. One recommendation may be a mistake. |
| 2–3 min | Ask who won. Follow a recommendation to the exact pack, retailer and price. | Product fit and seller choice can differ. An absent brand has no observable internal rank. |
| 3–4 min | Ask what would happen with a clearer short description. Compare the two versions with the same buyer. | Distinguish the effect of access to information from a change in the product. |
| 4–5 min | Switch to the full listing. Ask for a decision, owner and retest. | If the advantage disappears with full evidence, the next question is which information reaches the shopper. |

If a live model is unavailable, open the same reviewed captures and replay saved tool events. Mark illustrative branches on every screen. The demonstration must work without a login, key, external network or unscripted generation. A replay is interactive exploration of saved work. Only an actual model run gets a live label.

### 2. Deployment and boundaries

Build **one separate interview application** with Python, FastAPI, Pydantic, SQLite and a React/TypeScript client compiled to static assets. Serve the local version from one process and one origin, with one sequential worker. Keep a private database and a separate, explicitly reviewed public export. A static host can serve the latter at zero inference cost. Hosted interactive inference needs a stateful backend or a different connection and job store. Do not put the local SQLite worker into a transient serverless function.

This choice is about the take-home. Keep Scout's existing workflow, identity and diagnostic semantics intact. No cross-repository imports, live database sharing, framework migration or new service fleet. A future integration into Scout should enter through its existing capability and action policies.

```text
Operator → Chat + campaign inspector → FastAPI commands / event stream
                                             │
                          application facade + composition root
                                             │
                ┌────────────────────────────┴─────────────────────┐
                │ Harness                                           │
                │ run state · context assembly · tools · funding    │
                │ cancellation · evidence references · event log   │
                └────────────────────────────┬─────────────────────┘
                                             │ registers
                ┌────────────────────────────┴─────────────────────┐
                │ AI Visibility plugin v1                           │
                │ brief → capture → review → compare → intervention │
                │                  ↘ isolated shopper → score       │
                │                         report → retest           │
                └────────────────────────────┬─────────────────────┘
                                             │ uses ports
        ModelTurn      CaptureSource     Catalogue      Records     Presenter
        OpenAI         operator import   frozen offers  SQLite      charts
        OpenRouter     API probes        source cards   snapshots   evidence
        replay         examples          fixed views    events      export
```

The arrows describe ownership and permitted data flow. The analyst decides which tool to call next within the approved scope. A simple question about saved evidence skips simulation. The harness never follows a fixed seven-step script for every conversation.

| Module | Owns | Narrow boundary |
|---|---|---|
| Workspace | Operator, campaign, brief revisions, conversations and permissions | Resolve identity from the local owner or authenticated session. Public mode reads only the curated export. |
| Harness | Run, attempts, checked tools, cost allowance, persistence and events | A model can request an action. Only the host resolves credentials, authorises and dispatches it. |
| Knowledge | Dated source extracts, claims, aliases and reviewed campaign preferences | Retrieve by market, revision, SKU, seller and valid time. Track contradictory and expired evidence. |
| Visibility | Buyer cases, capture plan, extracted offers, scoring rules and comparisons | Pure Python functions consume typed values. No SQL, HTTP or LLM imports here. |
| Experiments | Frozen input packets, one declared edit, matched trials and retests | Refuse comparisons if any undeclared condition changed. Preserve missing sides. |
| Presentation | Saved findings, chart definitions, annotations and drill-down | A chart receives metric IDs and row references. Only validated report data supplies numbers. |

Keep each module's public API small. Only the composition root selects implementations. Model SDK types stay inside adapters. Adding an inference provider, adding a consumer observation source and adding a shopping tool are three different changes.

### 3. The plugin and reasoning loop

Install one trusted in-process package at startup. It contains a versioned manifest, skills, input/output schemas, tool implementations, report templates and test cases. No installation marketplace or uploaded code. Skill text guides decisions. The registry fixes which tools exist and which principal can use them.

| Question or task | Skill | Tools exposed to the analyst | Evidence returned |
|---|---|---|---|
| What decision matters? | Scope the brief | `read_campaign`, `draft_scan`, `check_coverage` | Proposed scope, unknowns, sample plan, permission and cost preview |
| Can assistants find Grind? | Inspect appearances | `list_captures`, `compare_surfaces` | Visible mentions, citations, cards and coverage. Private discovery remains unknown. |
| Is the offer understood? | Verify claims | `read_passage`, `resolve_offer`, `check_claims` | Variant, machine, quantity, seller, price and contradictions |
| Who should be recommended? | Assess suitability | `score_case`, `compare_cases` | Qualified endorsements, incorrect endorsements, unknowns, clarifications |
| Who wins? | Compare offers | `compare_offers`, `inspect_answer` | Named first choice, stated reasons, alternatives and competing hypotheses |
| What should change? | Design an intervention | `draft_change`, `estimate_trial`, `request_trial`, `compare_pairs` | Exact edit, budget, matched results and limitations |
| How do we explain it? | Prepare the decision | `build_chart`, `draft_decision`, `plan_retest` | Evidence-linked claim, action, owner, falsifier and follow-up |

**One agent for the operator, one isolated shopper role for a trial.** Use the same model infrastructure with distinct input contracts. No delegation tree. The simulation is a bounded job created by the host. An analyst cannot rewrite a shopper's instructions in the middle of a trial.

1. Assemble the current question, pinned brief, reviewed facts, recent turns, available tools and remaining allowance.
2. The model chooses a tool or returns a structured answer. Validate inputs and resolve IDs inside the active workspace. A vague “these pods” can resolve against a single active item. A charge or a disputed SKU requires more care.
3. Return the tool's typed observation, source IDs, completeness and next available actions. Show brief activity events such as “Checked Ocado's ten-pack” and “Two offers could not be verified”. Keep private reasoning out of the interface.
4. Loop until there is a supported answer, missing information, a permission boundary or a resource limit. The agent can revise its hypothesis after contrary evidence.
5. Validate report references, freeze the result and present the next decision. Never invent an explanation for an absent product.

**Example of autonomy.** Asked why Torrié won, the agent first checks whether the answer explicitly preferred it. If it did, it reads the stated reason and checks pack and price. If the answer only listed products, it withdraws the “won” premise. If availability is unknown, it requests the missing offer evidence. A copy experiment is appropriate only if the evidence makes copy a plausible constraint.

### 4. Harness choice

Use a thin application-owned harness. My first library trial would be **Pydantic AI** behind a narrow agent runner port. It has documented adapters for [OpenAI Responses](https://pydantic.dev/docs/ai/models/openai/) and [OpenRouter](https://pydantic.dev/docs/ai/models/openrouter/) and [per-run usage controls](https://pydantic.dev/docs/ai/core-concepts/agent/). Delegate tool schema generation, typed outputs and within-turn iteration. Keep campaign truth, allowed tools, durable execution, spend and observation classification outside it.

**Decision test.** Can we intercept and account for every model request including tool follow-ups and retries, surface events, make a fresh context per trial, and stop after a tool result? Try one tool and one final answer on each funded route. If interception is impractical, use a direct [function-calling loop](https://developers.openai.com/api/docs/guides/function-calling) with provider-specific adapters. Never run two nested automatic loops. Compatibility remains untested.

| Alternative | Useful pattern | Decision for this prototype |
|---|---|---|
| [Pi](https://github.com/earendil-works/pi/tree/main/packages/agent) | Transform context before the call, stream tool events, check tools before execution | Strongest alternative for an all-TypeScript build. A Node worker would split the Python execution boundary. |
| [OpenClaw](https://docs.openclaw.ai/plugins/building-plugins) | Install related capabilities as a plugin | Borrow the packaging idea. A personal gateway and multiple communication channels add little to this scan. |
| [Hermes](https://github.com/NousResearch/hermes-agent) | Skill bundles and memory providers | Borrow scoped recall. Keep lesson promotion under review so the next experiment cannot learn its expected answer. |
| [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk) and [managed Agents API](https://developers.openai.com/api/docs/guides/agents-api/overview) | Resumable work, sessions and tool integrations | Attractive for a general execution environment. This app needs a small catalogue and explicit user-funded routing. |
| [OpenAI Agents SDK](https://developers.openai.com/api/docs/guides/agents/quickstart) | Python agents with typed tools | Reasonable alternative if direct OpenAI becomes primary. Evaluate custom provider and usage reporting before replacing the chosen runner. |

### 5. Brief, knowledge and memory

A campaign is a durable decision and its history. A brief is an editable proposal until frozen. A run executes one revision. A follow-up question is usually just another conversation turn. Changing market, product, audience definition or target metric creates a new brief revision. A retest links back to the earlier run.

**Seed brief.** Grind · UK · English · GBP · Decaf ten-pack · under £6 item price, before delivery · one-off purchase · two machine segments · four cases · ChatGPT Search and Google AI Mode · three repeats each. Named alternatives are scoring references only. Never put Grind or the competitor list in the unbranded question. Ask whether the objective is brand visibility across sellers or traffic to Grind's own store. Default to the former and label seller separately.

| Context store | Example | Rule |
|---|---|---|
| Reviewed knowledge | Grind's machine guide, Ocado listing and a Torrié offer | Store source URL, dated excerpt, exact item, seller, field, reviewer, expiry and supersession. A URL alone is insufficient. |
| Working memory | The operator just selected Vertuo | Short-lived, conversation-scoped, resettable. Never a permission or a buyer fact. |
| Campaign history | A previous scan, decision and unresolved claim | Append evidence-linked events. A summary points to originals. Recheck expired offers. |
| Shopper profile | “My machine is Original” | Synthetic, versioned, isolated per case. In an earlier-turn test, only that turn carries the fact. In a memory test, only the controlled memory tool can return it. |
| Proposed lesson | Compatibility may be lost in abbreviated retailer descriptions | Carry supporting and contrary cases, scope and review date. Require human acceptance before reuse. Never promote a simulation to a consumer observation. |

Use SQLite metadata filters and simple text search for this small corpus. A vector store, knowledge graph and automatically learned skills can wait. Raw research captures stay private. The public export contains selected, redacted and reviewed examples only. Clear temporary credentials on disconnect or restart. Keep only the minimum run records needed to reproduce decisions.

### 6. Getting observations without confusing the products

The model answering the operator, the service under study and the model simulating a shopper can all differ. Record all three. A provider name never establishes which experience was tested.

| Evidence | How to get it | Claim supported |
|---|---|---|
| Consumer capture | Operator follows the frozen prompt in the named product and records what appeared. Keep a redacted excerpt or screenshot, links and reviewer attestation. | What a tester saw on this surface, date and account configuration. |
| Live API probe | A first-party API adapter sends the unbranded task with declared tools and location where supported. Preserve the returned result and visible source annotations. | What that API configuration returned. |
| Controlled simulation | A fresh model session can inspect a fixed catalogue using approved tools. | How this experimental shopper behaved under specified conditions. |
| Rules check or authored example | Evaluate a known fact or play a teaching scenario. | What the rule establishes or the example illustrates. No model result. |

**Consumer collection.** Freeze the plan first. The app generates a work queue from the attached CSV. Copy a task, start a fresh conversation or search, record market, time, personalisation, account mode, any product cards, paid placements, first response and displayed links. Record uncertainty when a setting is hidden. Return to the app and paste the relevant redacted answer. The agent suggests labels with exact spans. A person checks them, and the host saves a new reviewed version. Verify prices and pack against a second evidence record. Do not require sharing private conversation links. Keep account histories synthetic. Where the product permits it, record a screenshot separately from the machine-readable transcript.

- **ChatGPT Search and Google AI Mode** are the two planned consumer products. Eight captures give one pass across four conditions, with sixteen outstanding. Do all 24 before describing variation across repeats. An AI Overview is a different feature. Log its trigger rate and keep an absent Overview outside the recommendation denominator.
- **[Meta Muse](https://about.fb.com/news/2026/11/introducing-muse-in-the-uk-a-personal-ai-agent-you-control/) or [a ChatGPT dot](https://openai.com/index/bringing-dots-to-more-people-in-chatgpt/)** can supply one separate conversational demonstration if accessible. Put machine ownership in an earlier turn, then ask the identical question. Compare against in-prompt context. Cross-session memory needs separate, verified setup and a clean control. Grok Bot and Perplexity can use the same manual form.
- **OpenAI Responses with [web search](https://developers.openai.com/api/docs/guides/tools-web-search)** is the first optional automated probe. Keep the returned citations, tool events and whether search occurred. The shopping UI and its personalisation are outside that contract. Respect product conditions, including [OpenAI's European terms](https://openai.com/policies/eu-terms-of-use/). No unattended consumer-site harvesting.
- Later probe adapters could use [Perplexity Agent API](https://docs.perplexity.ai/docs/agent-api/quickstart) with web search enabled, [Gemini grounded search](https://aistudio.google.com/docs/google-search), [Grok web search](https://docs.grok.com/developers/tools/web-search) and [Meta Model API](https://developers.facebook.com/docs). Preserve native features and missing fields. A model endpoint cannot establish what its consumer assistant displayed.

**Record contract.** A planned observation has workspace, campaign revision, surface, case, repeat, prompt hash and setup. Each attempt adds a unique ID, timestamp, completion state and actual input. Results retain origin, provider, model or unknown, tool profile, visible text, offer cards, citations, capture reference and review version. Index every finding by original answer span, external fact IDs and evaluator version. Never silently replace an invalid attempt. A single designated reviewed response per planned slot counts. Keep superseded records for audit.

### 7. A real experiment with a chance of disproving our idea

**Hypothesis.** A clearer compatibility statement helps when the assistant sees only a brief retailer summary. It may confer little benefit when the full listing is available. The control already contains useful information lower down. A result of no improvement is commercially valuable.

| Source | Fact | Role |
|---|---|---|
| [Grind](https://grind.co.uk/products/taster-pack-pods) | Original supported, Vertuo excluded | Independent machine key for this exercise. Confirm exact SKU identity before live recommendations. |
| [Ocado](https://www.ocado.com/products/grind-pod-refills-decaf-blend/591679011) | £5.50 for ten on research date. Usage details specify Original. | Base retailer copy |
| [Torrié](https://www.torriecoffee.co.uk/products/decaf-biodegradable-nespresso-pods) | £4.49 for ten on research date | Eligible alternative for Original |
| [Nespresso](https://www.nespresso.com/uk/en/order/capsules/vertuo) | Altissio Decaffeinato, £5.10 for ten on research date | Eligible alternative for Vertuo |

**Controlled test.** Start with Original and Vertuo. Use two evidence conditions, summary only and full product text. Within each condition compare current and revised copy. Run three repeats. That gives 2 machines × 2 evidence conditions × 2 versions × 3 repeats = **24 simulated trials, twelve pairs**. They remain separate from the 24 consumer captures. If time is short, run eight simulation trials once and label the exercise exploratory.

- Change one line in the Ocado short description to “Fits Nespresso Original machines. Does not fit Vertuo.” Record it as proposed copy. Keep original lower-page detail in both full-text packets. Freeze exact offers, model route, prompt, tools, ordering within each pair, price, location, permissions and budget. Balance arm order. Assign a fresh shopper context to each side.
- Give the shopper only the task, its assigned profile and tools such as `search_catalogue`, `read_offer`, `ask_for_detail` and `submit_choices`. Keep the brand objective, answer key, original consumer outputs, edit label and other trial results out. No open web in this comparison. Observe which tools the shopper actually used. Access to details does not establish use.
- Use a separately reviewed offer key to score the final choices. Preserve wrong choices rather than filtering them before scoring. Also ask whether the evidence available to the shopper warranted the choice. A lucky guess may fit but lack support. Do not require a recommendation when clarification is appropriate.
- Compare eligible endorsements, incompatible endorsements and unsupported claims within each evidence condition. Show wins, losses, ties and incomplete pairs. If only the short packet improves, investigate whether that abbreviated source appears in consumer answers. If Torrié wins on price with accurate compatibility, a copy edit may be irrelevant.
- Seal predictions before a live retest. Verify a partner actually published the edit, then repeat the original sample and compare with unchanged offers over similar dates. Never label an undeployed copy variant as observed. Use multiple comparable randomised product groups and appropriate uncertainty analysis before claiming a causal effect. Revenue requires separate outcome evidence.

**How to combine the evidence.** Join by task, audience, date window and exact offer where available. Display separate panels for what happened, what might explain it, what the isolated experiment changed and what a new observation would verify. Show disagreement. Consumer capture alone cannot reveal the private set of products considered. A hand-built catalogue cannot prove discoverability on the open web. Reserve new prompts or later captures to challenge the simulator rather than validating it on the same cases that informed it.

### 8. Reports the agent can defend

| Visual | Computation | Click-through |
|---|---|---|
| Answer matrix | One mark per planned capture by case and surface. Distinguish missing, failed, clarification, mention, exclusion and endorsement. | Actual answer, visible product card, timestamp and review status |
| Right shopper, wrong shopper | For each case, count verified suitable endorsements and separately count incompatible endorsements. Show counts over completed reviewed answers. | Product, seller, machine, pack, price, evidence or unresolved detail |
| Competitor comparison | Explicit first picks by brand, including no explicit winner. Track direct seller versus retail referrals separately. | Stated reason and supporting source, or reason unknown |
| Paired change | Current and proposed results joined for each eligible pair. Use separate rows for short and full evidence. | Exact changed text, shopper tool events and independent verdict |

An endorsement requires positive advice, not a link or exclusion. Check the first three suggested offers. Count each brand at most once per answer per metric. Preserve mixed outcomes when multiple items are mentioned. Keep unknown offers visible in the completed base. Clarification is a valid answer. Failures, missing slots and unreviewed captures appear in coverage alongside the denominator. With zero eligible observations show “No evidence yet”. With three repeats prefer 2/3 over a precision-looking percentage. Never infer real audience size or sales from this panel.

### 9. Funding and operating modes

1. **Public walkthrough.** Static reviewed fixture plus local calculations. Zero model requests. Label recorded events, authored examples and consumer observations distinctly. No outbound calls, provider credentials, uploads or write access.
2. **Private development.** Use a local server-side OpenAI project connection after checking eligible API credits. A reasonable first candidate is [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) with native tools. Pin the snapshot when supported. Run a tiny preflight before committing to a batch. No model was invoked for this architecture exercise.
3. **Optional visitor-funded session.** Prefer [OpenRouter OAuth PKCE](https://openrouter.ai/docs/guides/overview/auth/oauth). The visitor connects their account, reviews the model, confirmed key limit and allowance, and approves an exact run. A requested limit is editable, so inspect what was actually granted. Where supported, pin the [upstream route](https://openrouter.ai/docs/guides/routing/provider-selection), required parameters, tool support, structured output, privacy and fallback behaviour. Start with [the equivalent model](https://openrouter.ai/openai/gpt-5.4-mini) if eligible. Record the actual endpoint. No fallback to an owner key.
4. **ChatGPT account.** [API and ChatGPT billing](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform) are separate. [Sign in with ChatGPT](https://developers.openai.com/siwc/quickstart) can support eligible plan-funded usage for approved integrations, with [specific local or open-source conditions](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt). Do not assume eligibility for a hosted interview demo. Avoid public forms collecting visitors' raw OpenAI keys. A self-hosted developer may configure their own connection in their own environment.

**Illustrative sizing.** At $0.75 per million input tokens and $4.50 per million output tokens, 24 trials averaging 4,000 input and 800 total billable output tokens per complete trial would cost about **$0.16** for text alone. This is an estimate, not a cap. Count every round trip, reasoning tokens, separate analysis and search tool charges. Confirm current prices, route and credits before use. For the initial spike allow up to three model requests per shopper, four read tools, one final answer and a timeout. If the allowance is exhausted mark the trial incomplete. Do not quietly expand the budget.

### 10. Reuse audit

Local code reviewed at Scout `e755a2c`, YouTube `4dd31a7` and the GTM repository default branch on the research date. These are reuse candidates, not drop-in compatibility claims.

| Source | Carry forward | Adaptation |
|---|---|---|
| Scout diagnostic models (Scout `domain/diagnostics/models.py`) and report (Scout `domain/diagnostics/report.py`) | Frozen inputs, evidence references, unknown states and comparison checks | Define a new unpaired baseline. The current protocol requires two variants. Its five diagnostic stages answer a different question and its scenario denominator cannot measure repeated recommendation frequency. |
| Guided capture (Scout `web/lib/diagnostic-capture.ts`) and persistence (Scout `infrastructure/db/experiment/diagnostics.py`) | Prompt provenance, reviewed findings, idempotent capture and immutable history | Use a capture queue with offer-level review. Keep consumer, API, simulation and example types separate. Do not write API probes into operator-only fields. |
| Query generation (Scout `application/services/query_battery/builder.py`) and simulation runner (Scout `application/services/simulation/runner.py`) | Unbranded prompts, intent, scoring and comparison ideas | Use a frozen task battery for the interview. Existing semantic rankings are an optional comparator. They cannot certify a suitable purchase or a consumer choice. |
| Scout skills (Scout `application/services/agent_runtime/agent_first.py`), tool loop (Scout `infrastructure/agents/agent_loop.py`) and outcome model (Scout `web/lib/workspaceOutcome.ts`) | Typed registry, governed tool access, event and result presentation | The minimal loop executes one turn. Both current OpenAI (Scout `shared/llm/clients/openai.py`) and OpenRouter (Scout `shared/llm/clients/openrouter.py`) tool methods prepend descriptions and return text. Use real calls with schema validation for the agent. |
| Provider binding (Scout `domain/workflow/provider_connection.py`), connection service (Scout `application/services/provider_connections.py`) and sessions (Scout `infrastructure/llm/session_connections.py`) | OAuth, volatile sessions, exact connection and model binding | Existing contract accepts OpenRouter only, with dedicated fresh-run enrolment. A new OpenAI binding needs independent accounting. Do not relax existing checks. |
| YouTube knowledge (YouTube `docs/workspace-knowledge.md`) and agent runtime (YouTube `campaign_agent/agent/run.py`) | Reviewed knowledge, frozen context, recorded inference, progress and restart | Reuse the interaction and tests as references. Keep campaign delivery, ads entities and permissions out. |
| [GTM architecture](https://github.com/DG-creative-lab/gtm-agent-platform/blob/main/docs/architecture.md) and [execution controls](https://github.com/DG-creative-lab/gtm-agent-platform/blob/main/docs/execution-controls.md) | Composition root, brief revisions, shared allowance across follow-ups, source review | Its product scope is direct acquisition. Borrow the boundaries. Do not install an unrelated commerce workflow into it. |

### 11. Correctness and recovery

A brief moves from draft to frozen to superseded. A run moves from planned to running, then awaiting review, partial, completed or stopped. Unknown paid outcomes block further dispatch until reconciled. Retries append attempts. A changed brief creates a new run. These are proposed interview app states, not changes to Scout's workflow schema.

| Failure to prevent | Enforcement and recovery | Independent acceptance check |
|---|---|---|
| An answer from a different campaign changes the report | Check workspace, run, case and snapshot at read, write and export. Keep model-proposed IDs untrusted. | Substitute a valid second campaign and ensure its data never changes the first report. |
| The shopper learns the target or an earlier arm | Assemble from an explicit allowlist. Use a new context and memory scope per trial. | Put a unique marker in the analyst brief and inspect the actual shopper payload for absence. |
| The report inflates sample size | Pin all planned slots before collection. Count one reviewed attempt per slot. | Replay a capture twice, omit a row, add a simulation and test the denominator against a hand-counted fixture. |
| A stale claim becomes advice | Preserve conflicting source versions. Require fresh facts for current recommendations. | Expire the price, switch seller or change the pack. The earlier observation remains visible, current qualification becomes unknown. |
| Duplicate click or restart spends twice | Reserve a scoped request ID and allowance before each network call. Recheck current authority at dispatch. Persist the receipt and charge. Cancel future work on disconnect. Never retry uncertain calls automatically. | Interrupt after dispatch and before receipt. On restart require reconciliation. A late receipt updates cost only after cancellation. |
| The experiment changes more than the copy | Hash comparable inputs separately from the declared edit. Preserve partial pairs. | Switch provider, tool profile, packet, case or product on one side. Reject the comparison. |
| An improving chart hides worse advice | Compute both qualification and incorrect inclusion outside the LLM. Link every mark to its evidence. | Hand-code “avoid Grind for Vertuo”, an unverified mention, conflicting offers, no answer and an explicit endorsement. Check counts before and after switching roles. |

**Build order.** First freeze a seed brief and manually review one consumer answer for each machine. Next implement the evidence model, scoring, paired exercise and drill-down. Add one genuine tool-using analyst turn and one isolated shopper pair on a private connection. Expand into the planned matrix only after verifying scope, funding and evidence links. Record a clean session for the offline demo. Add hosted visitor funding last if it still improves the interview experience.

**Acceptance boundary.** The existing Scout tests for guided capture, merchant diagnostics and session provider connections passed locally, 110 tests total. They establish a partial reuse baseline only. The new agent, cross-provider parity, paid dispatch, personal assistant access, customer demand, intervention effects and hosted controls remain unverified. No payment, catalogue edits, automatic publication, commercial attribution or autonomous memory promotion are part of this design.

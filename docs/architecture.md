# Architecture map

GTM Lab runs as one Python service with a React interface. The host supplies the authenticated workspace, storage, model connection and allowed effects. AI Visibility Scan is the installed plugin. Its shared tools serve new campaigns. The Grind example adds a scoped set of retail studies.

The [private pilot](mvp-demo.md) uses an isolated temporary workspace for each visitor. It limits available routes and runs the offline analyst. The visitor build omits the evaluation dashboard. Its [packaging script](../scripts/package_pilot.py) lists the case data and files required for replay verification.

[Returning reviewers](hosted-workspaces.md) start offline and can connect a personal model account. The access service maps each reviewer to a PostgreSQL schema. Two reviewers can use the same project ID independently. The local operator and disposable pilot use SQLite. Both storage adapters share [campaign, history and evidence queries](../gtm_lab/adapters/relational.py).

## Where changes belong

| Responsibility | Owner | Examples |
| --- | --- | --- |
| Harness | [harness](../gtm_lab/harness) | Model loop, plugin and store interfaces, execution budgets, memory selection and run events |
| Workspace | [workspace](../gtm_lab/workspace) | Workspace defaults, onboarding, project and conversation selection |
| Campaign | [campaigns](../gtm_lab/campaigns) | Validated brief, buyers, evidence plan, wording annotations, offer inputs and persisted snapshot loading |
| Knowledge base | [knowledge_base](../gtm_lab/knowledge_base) | Versioned brand profiles, policies, product snapshots, research leads and approved client procedures |
| AI Visibility | [plugins/ai_visibility](../gtm_lab/plugins/ai_visibility) | Study, review, analysis, experiments, scoring and reporting guidance |
| Integrations | [adapters](../gtm_lab/adapters) | SQLite, PostgreSQL, local MiniLM, model providers, OpenRouter authorisation, merchant reads and [Google samples](response-collection.md) |
| User interface | [frontend](../frontend) | React workspace, plugin controls, chat and onboarding |

[Bootstrap](../gtm_lab/bootstrap.py) binds the selected snapshot to the installed plugin. [HTTP](../gtm_lab/server.py) and the [CLI](../gtm_lab/__main__.py) provide entry points. The server serves the Vite build from frontend/dist. The only browser source tree is frontend.

## Ecommerce lead view

[Visibility scan](../frontend/plugins/ai_visibility/Lead.tsx) requests `GET /api/projects/{project}/lead?case=…`. The [lead module](../gtm_lab/plugins/ai_visibility/lead.py) resolves the shopper and projects the existing campaign review into a read-only response. The existing capture queue, research controls and campaign decision keep their own validation and write paths.

Only the original bundled Grind project can add the guided case. It verifies the frozen prompts, recorded recommendation cards and saved page observations against pinned digests, then checks the exact link and target blends. If the example is unavailable the project review remains usable. Changing a hypothetical export is a UI choice. It cannot modify evidence or submit a feed.

Guided conversations use the same bounded harness with a separate revision and four read-only case tools. The revision isolates recalled turns. The tools read the verified example and ignore project captures. The app restores the case mode from the saved turn when a chat reopens. This separation is for evidence quality. The workspace still has a single local owner.

[AI platforms](../frontend/plugins/ai_visibility/Platforms.tsx) uses the planning registry and the current project's actual tasks, coverage and records. The platform review accepts only a supported source with tasks in the active project. Its single read-only tool filters observations before product reconciliation and reports provider counts separately. The harness revision includes the project study revision and platform. Guided revisions include the hypothetical feed choice. Saved conversations recover their scope from the stored revision. The standard project agent retains its original tool set.

The capture URL carries the project, task ID and platform. A mismatch blocks the question until the operator makes a valid selection. Browser history tracks the case step, wording pair, hypothetical URL choice and return shopper. The view can reconstruct a suggested question. Credentials, response text and arbitrary draft edits stay out of navigation state.

## Inside AI Visibility

- [manifest.yaml](../gtm_lab/plugins/ai_visibility/manifest.yaml) declares the plugin version, ordered skill list, tool descriptions and display labels. [Catalogue validation](../gtm_lab/plugins/ai_visibility/catalogue.py) checks tool IDs against the installed Python functions and validates the installed files at startup. The Plugins screen receives public metadata.
- [skills](../gtm_lab/plugins/ai_visibility/skills) contains shared instructions, ordinary chat procedures and separately scoped research skills. The model initially sees the directory and common rules. The harness adds selected procedures during the turn. Offline turns use [routing rules](../gtm_lab/plugins/ai_visibility/routing.py).
- [tools](../gtm_lab/plugins/ai_visibility/tools) binds read-only operations to the selected shopper and evidence. Only the host can write a reviewed capture or run a separate paid trial.
- [domain](../gtm_lab/plugins/ai_visibility/domain) validates captures, matches observation slots and prepares the evidence shown to a shopper.
- [experiments](../gtm_lab/plugins/ai_visibility/experiments) owns annotated wording comparisons, retest proposals and isolated shopper trials. [Evaluators](../gtm_lab/plugins/ai_visibility/evaluators) calculate fit, eligibility and reviewed coverage.
- [Visualisations](../frontend/plugins/ai_visibility/visualisations) render the structured results in React. The [review queue](../frontend/plugins/ai_visibility/ReviewQueue.tsx) records human judgements.
- [Fixtures](../gtm_lab/plugins/ai_visibility/fixtures) contains synthetic test input. [Example campaigns](../data/examples) are separate onboarding data. Project data stays in the selected workspace database.

### Which code belongs in tools?

The [handlers](../gtm_lab/plugins/ai_visibility/tools/handlers.py) implement the analyst's read-only operations. Each turn creates a `Tools` instance bound to the campaign, shopper and reviewed observations. The [registry](../gtm_lab/plugins/ai_visibility/tools/registry.py) explicitly lists callable methods in `HANDLERS` and binds the permitted subset to this instance. The full pilot exposes 38 handlers. A fresh campaign receives 16. An evidence-specific turn can narrow this to one.

The file location of a function gives it no permission to run. The [catalogue](../gtm_lab/plugins/ai_visibility/catalogue.py) checks the installed manifest against the explicit list. The [plugin](../gtm_lab/plugins/ai_visibility/plugin.py) restricts the available tools and the [harness](../gtm_lab/harness/loop.py) supplies skill guidance and records calls. External research and approval remain host operations.

| Responsibility | Example | Recommended home |
| --- | --- | --- |
| Model-facing adapter | `check_sources` combines approved knowledge with campaign evidence for the selected product. | `tools/` |
| Shared campaign service | [Planning](../gtm_lab/plugins/ai_visibility/planning.py) supports HTTP clarification and preview, the workspace strategy and the analyst plan. | Plugin planning module |
| Shared calculation | [Recommendation comparison](../gtm_lab/plugins/ai_visibility/recommendations.py) supplies both the compact tool result and the dashboard. | Plugin analysis module |
| Data access or external effects | The library repository resolves the selected product. The host approves a network operation. | Workspace or research ports and their adapters |

To add an operation, define its method on `handlers.Tools`, register it explicitly, declare the manifest entry and link its skill. The catalogue checks installed methods and bindings at startup. Add it to the shared tools only after verifying the operation across campaigns. The registry still exposes `Tools` for existing callers. New callers that need the class directly should import it from `tools.handlers`.

The [two-brand evaluation](knowledge-evaluation.md) illustrates the distinction. The live analyst combined verification and a source lookup. The offline route displayed only its last report. The difference comes from how the results are presented. The [paired skills evaluation](skill-comparison.md) holds the business tools constant while switching the skill catalogue on and off.

## Clarification and approval

The [planner](../gtm_lab/plugins/ai_visibility/planning.py) separates requests for information from permission to save. The [UI](../frontend/plugins/ai_visibility/Planner.tsx) groups editable questions and multiple choices. The design draws on Pi’s [questionnaire](https://github.com/badlogic/pi-mono/blob/main/packages/coding-agent/examples/extensions/questionnaire.ts), Hermes’ [clarify tool](https://github.com/NousResearch/hermes-agent/blob/main/tools/clarify_tool.py) and Pydantic AI’s [deferred tools](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/).

Guided setup uses local Pydantic schemas and ordinary HTTP requests. Clarify and preview have no writes. Approval checks a digest of the project name, campaign snapshot and generated plan, then saves through the existing project service. This detects a stale preview. It provides no authentication or permission to collect data. The plan view is derived from the snapshot using the installed planner version. Existing advanced imports still create projects directly.

The read-only `plan_campaign` tool loads the planning skill and prioritises checks using reviewed evidence. If a later live investigation needs to pause mid-turn, Pydantic AI can defer a question or tool approval, persist the scoped message history and resume with results matched to the original call IDs. The current setup has no suspended model run.

## Research across client projects

A product brief and its reference documents live in one campaign revision. The server resolves the signed-in reviewer and project before it loads the campaign. Each hosted reviewer has a separate PostgreSQL workspace. A local SQLite workspace belongs to one operator. The [workspace knowledge base](workspace-knowledge.md) lets the operator reuse an approved brand and product across campaigns. The planner saves one selected version alongside each brief. The agent cannot browse other campaigns or the rest of the workspace catalogue.

| Decision | Responsible component | Boundary |
| --- | --- | --- |
| What is the product and whom are we studying? | [Research scope](../gtm_lab/plugins/ai_visibility/research_scope.py) and [planner](../gtm_lab/plugins/ai_visibility/planning.py) | Explicit labels in the brief take precedence. Compatible notes can suggest missing brand, product, market, objective, audience, behaviour and demographics. The user reviews editable suggestions. |
| What needs clarification? | [Research scope skill](../gtm_lab/plugins/ai_visibility/skills/research-scope/SKILL.md) and `resolve_research_scope` | The analyst sees the approved fields, matching document titles, discrepancies and gaps. Free text stays reference material. No document can install tools, choose platforms, set fit or grant permission. |
| Which checks can run? | [Plugin catalogue](../gtm_lab/plugins/ai_visibility/catalogue.py) and [binding](../gtm_lab/plugins/ai_visibility/plugin.py) | General campaigns get the shared tool set. The matching UK pilot also gets the archived storefront, simulation and merchant tools. The host applies further restrictions for an evidence-specific question. |
| Which information leaves the project? | [Investigation](../gtm_lab/plugins/ai_visibility/investigation.py) and [research ports](../gtm_lab/harness/research.py) | The server binds a search, a page reader and a structured assessment to one authorised run. Only brand, product and market are selected from the brief. The question, accepted answer, citations and public page excerpts supply the other evidence. Live analyst chat is separate and can include campaign documents. |
| What counts as evidence? | [Commerce parsers](../gtm_lab/plugins/ai_visibility/commerce) and [listing checks](../gtm_lab/plugins/ai_visibility/listing_checks.py) | Merchant facts require attributable pages. A client claim or generated search plan cannot verify availability. Missing pages, ambiguous offers and unattributed quotations remain unresolved. |

For example, a team supplies a brief for Field and pastes a product sheet specifying binoculars and Ireland. The planner suggests those two fields and identifies their source. A sheet for another brand is excluded from prefill. Conflicting product sheets require clarification. Changing a document after preview invalidates approval. The unbranded shopper search uses the approved question alone. A separate investigation of an accepted result can then use the confirmed subject to look for the manufacturer and local retailers. Only provider citations can initiate page reads. A failed investigation needs explicit approval to retry.

The [OpenRouter adapter](../gtm_lab/adapters/web_experiment.py) and [public HTTPS reader](../gtm_lab/adapters/public_pages.py) implement the ports. The existing limits remain one follow-up search, eight listing reads and one assessment. Without readable evidence the agent skips assessment. A saved result can be inspected offline. Planning and review do not spend provider credits.

### Pilot and evaluation boundaries

The [Grind pilot](../gtm_lab/plugins/ai_visibility/pilots/grind.py) recognises an approved UK Grind decaf pod brief. The original question variants, ten-pack validation criteria, reviewed pod matching rules and fixed destination and barcode missions live under [pilots](../gtm_lab/plugins/ai_visibility/pilots). The recorded scenario still depends on specialised catalogue, merchant, simulation and storefront code and its frozen evidence. Extending those studies to a new category requires an explicit policy, appropriate evidence and regression tests. A client document cannot make a fixed connector safe for new domains.

The standalone [retail trials](../evaluations/retail) exercise adaptive search, source selection, compatibility and reconciliation against their original protocols. They can reuse the application parsers. The application has no dependency on those trials or their Markdown instructions. The hosted bundle retains the specific replay assets listed in [the packaging script](../scripts/package_pilot.py).

[Scope tests](../tests/test_research_scope.py) cover conflicting sources, incomplete inputs and dependency direction. [Workspace tests](../tests/test_workspace.py) exercise approval, chat and project isolation. [The hosted browser scenario](../frontend/hosted.test.mjs) uses a simulated provider to verify the handoff and persistence without spending credits.

## Discovery evidence

The [digital coverage module](digital-coverage.md) stores a separate append-only series of source registers for each project and campaign revision. Host actions check the submitted register digest and commit with a second comparison under the SQLite write lock. Each agent run reads a single snapshot. The register digest participates in the plugin version so previous evidence is excluded from automatic recall after a change. Capture identity stays tied to the campaign revision. Runs keep their original evidence.

## Product identity

The [resolver](../gtm_lab/plugins/ai_visibility/identity.py) derives a separate row for each reviewed seller page and blend, with a shared trade item key only when the reviewed identifier and pack evidence allow one. The read-only comparison endpoint resolves listing IDs against the active project and checks the register revision. The agent calls the same comparison code. Source reviews retain distinct offer terms and invalidate stale results. Earlier UK research records receive the added variant evidence on load. Human reviews and historical snapshots are preserved.

## Autonomous campaign turns

The [planning loop](../gtm_lab/harness/planner.py) runs when a chat turn explicitly selects research objectives, combined research, campaign planning, product research or source selection. The [campaign mission](../gtm_lab/plugins/ai_visibility/autonomous.py) narrows installed tools, projects evidence and validates handoffs. The selected model returns a structured plan. Only the host runs the next read and records its result. [Evaluation and limits](autonomous-campaigns.md) cover the live model and offline policy separately.

The [objective mission](../gtm_lab/plugins/ai_visibility/objectives.py) checks the brief, reviewed platform evidence, product support and any eligible merchant records. It uses a narrower output schema once every area has been read. The model proposes questions and order. The host enforces evidence coverage, prerequisites and follow-up destinations. The saved plan is tied to the project, brief, register, merchant observations and eligible responses. [Research objectives](research-objectives.md) explains the model evaluation and review boundaries.

The [multi-objective coordinator](../gtm_lab/plugins/ai_visibility/programme.py) validates the parent agenda against the chat, shopper and current project evidence. It shares four checks across ready questions, with a separate public page limit inside that allowance. A finding can retire checks, change the order or inform another question. The host builds one report with evidence references, dependencies and outstanding work. [Combined research](multi-objective-research.md) explains the live trial and offline replay.

[Resumption](../gtm_lab/plugins/ai_visibility/resumption.py) uses the existing run history as research state. The host reconciles per-question evidence digests and dependencies, retains historical references and exposes a fresh local tool set for changed or unfinished work. The latest report, evidence snapshot and ancestor feedback guard each new turn. [Recovery boundaries](multi-objective-research.md#recovery-boundaries) cover interruptions and stale requests.

The [research mission](../gtm_lab/plugins/ai_visibility/pilots/research.py) has a separate skill index and four checks over three fixed public URLs. It validates the proposed order before each read, projects HTML into product facts and requires a decision supported by all observed checks. The server validates the project and stores the turn in the selected chat. See [research execution](autonomous-research.md) for network access, replay and the boundary between research and reviewed evidence.

The [source selection mission](../gtm_lab/plugins/ai_visibility/pilots/source_selection.py) computes a reference identifier from the project’s reviewed retailer records. It builds a fresh set of tools for each turn. Directory results can introduce additional approved retailer paths. Each observation removes every path for the site just checked. A conflict or a second corroborating site ends page access. [Evaluation and evidence limits](source-selection.md) describe the difference between selecting, verifying and approving sources.

## Workspace procedural memory

[Workspace procedures](workspace-procedures.md) belong to one workspace, brand version, market and optional SKU. The repository filters scope and expiry before the [plugin](../gtm_lab/plugins/ai_visibility/procedure_tasks.py) ranks titles, triggers and exceptions with the [local encoder](../gtm_lab/adapters/minilm.py). Close matches pause for a user choice. Explicit exceptions apply to selected procedures as well. An optional responsible team travels with the reviewed body and stays out of similarity scoring. The host rechecks the revision and supplies at most one advisory checklist before the first model decision. A model can draft guidance. Only a reviewer can approve it. Client procedures have no tool bindings and never enter the installed manifest.

## Progressive skill discovery in ordinary chat

The [shared harness](../gtm_lab/harness/skills.py) uses [Pydantic AI on-demand capabilities](https://pydantic.dev/docs/ai/capabilities/on-demand/). A plugin supplies a tuple of indexed skills and can link an evidence handler to a skill ID. A plugin without skills passes an empty tuple. The plugin owns domain-specific routing.

1. On startup the app validates and fingerprints each installed procedure. The index holds its declaration, location and digests for the body and linked references. The package supplies its name and description in YAML frontmatter. The manifest assigns labels and tool bindings. Client files and campaign inputs cannot register skills.
2. The first model request carries the common analyst instructions, skill IDs and short descriptions, plus the read-only tools and the framework loader. The model can request a listed procedure with **load_capability** before choosing an evidence tool.
3. For a straightforward comparison, the model calls the offer tool directly. The harness attaches competitive analysis to the next request with the result. That automatic load adds no request. A later request for presentation guidance can help frame a decision memo.
4. The harness reads each selected procedure once per turn and verifies its digest. For digital coverage it adds only the reference matching the tool that ran. The [skill review](workspace-knowledge.md#skill-architecture-review) explains the grouping decisions. A changed file interrupts the run until restart. An explicit load counts against the same four-call budget as evidence tools. It never grants extra operations or counts as an observation.
5. Activity shows the recorded trigger for each skill. The procedure text stays out of the activity record and subsequent turns start with a fresh selection. Prior answers are still subject to the existing memory rules.

Offline mode picks tools by the plugin's deterministic rules and exercises the same linked loads. Its answers come from tool results. The two skills without a linked tool, audience research and presentation, are available to the live model on request. The isolated shopper trial receives neither the catalogue nor analyst guidance.

The tools already execute inside the process. A separate command package would add another interface to maintain. Revisit one if other applications need independent access to these operations. Deferred skill text can reduce irrelevant context, while the catalogue and explicit requests add overhead. Measure actual provider usage before claiming cost savings.

## Follow a question

1. The operator opens a project and a chat. The scoped repository checks that the chat belongs to the selected project. The host reads its snapshot and checks plugin activation.
2. For a wording question, the analyst can check sources and compare both variants with the same shopper and evidence. Policies enter the model as reference material. The skills and available operations come from the installation.
3. The harness records tool events and the host displays the result. An annotated change in fit leaves reviewed consumer coverage unchanged. A human must separately review a matching answer.
4. Repeating an operation with matching inputs replays the saved answer. A changed plugin revision conflicts with an old operation ID. Use a fresh operation and restate the question after an upgrade. Existing conversations remain readable. The agent only recalls turns with matching chat, model, route and plugin revision.

## Expanding the workspace

| Goal | What to change | How to verify it |
| --- | --- | --- |
| Investigate another brand today | [Create a project](onboarding.md) with its own brief, sources, shopper profiles and questions. Keep client inputs in the campaign snapshot. | Switch between the two projects. Check the brief, evidence, chat history and active tools for each. |
| Extend AI Visibility | Implement a tool handler, add the manifest entry and update the browser prompt, offline routing and tests. | Check the tool against both the Grind campaign and an unrelated brief with missing inputs. |
| Install a second service in future | Implement the [plugin contract](../gtm_lab/harness/ports.py), connect it in [bootstrap](../gtm_lab/bootstrap.py), add per-plugin activation and provide compatible inputs, checks and views. The current host still assumes AI Visibility in several places. | Run both services in one project. Disabling one should leave the other available. Check that neither recalls the other's answers or reminders. |
| Add multi-user client accounts | Extend the single-reviewer model with explicit team membership and roles for shared workspaces. Scope stored records, exports, credentials and [review history](observability.md) to the authorised tenant. | Test two tenants with overlapping project names. Attempt direct access using the other tenant's IDs, repeat after revoking membership and check that recall and operation replay respect the same boundaries. |

Restart the service after editing bundled skills. The revision includes campaign data, the manifest, analyst instructions and fingerprints of installed skills. Bump the manifest version for changes in code behaviour.

## What a live model receives

Use only inputs approved for the configured provider. A live analyst turn can include the question, up to four matching earlier turns, approved campaign and brand material, shopper, relevant skills, a selected workspace procedure, reviewed reminders and evidence tool results. The latter may include product facts and research leads. Drafting a procedure can send an existing matching procedure and the operator’s correction.

The planner receives a narrower task packet. Objectives use selected brief fields and evidence gaps. Combined research uses ready questions and compact findings. Autonomous planning uses the shopper and remaining plan without ordinary chat history. Product and source missions can include SKU, barcode, eligible URLs, review status and extracted public facts. The isolated shopper trial uses its own synthetic profile and product text.

Ordinary analyst turns allow five model requests and four tool calls including explicit skill loads. Monetary limits depend on the provider. [Web experiments and investigations](hosted-workspaces.md#connect-a-model) have separate approvals and budgets. If interrupted, preserve the operation ID and check provider activity before initiating a new paid turn.

## Verification

The [discovery tests](../tests/test_discovery.py) cover selective disclosure, duplicate requests, revision changes, budget enforcement, concurrent turns and an unrelated synthetic plugin. The [plugin tests](../tests/test_plugin.py) exercise installed skills and tools, malformed installations and revision isolation. [Workspace tests](../tests/test_workspace.py) cover an independent campaign, scoped history, disabled tools and access to the public catalogue. [Agent tests](../tests/test_agent.py) cover review integrity, model limits, operation replay and trial separation. Run `make check` from the project root. Live provider quality and production access controls are outside these checks.

## Merchant evidence

The [merchant comparison](merchant-readiness.md) joins a separate project and campaign snapshot with reviewed catalogue rows. Only the operator can refresh the three fixed pages or compare an export. The host checks the evidence revision again during the storage transaction. The plugin fingerprint includes the merchant snapshot, so a new check invalidates prior analyst context without changing the catalogue stamp or historical observations. The read-only tool, hypothesis generator and workspace share the same destination check.

### Commerce protocols

The [UCP connector](../gtm_lab/plugins/ai_visibility/ucp.py) accepts four fixed catalogue probes and six pairs of fixed shopper searches for one UK product group. The operator triggers discovery and retrieval. The [protocol comparison](../gtm_lab/plugins/ai_visibility/protocols.py) combines independently dated answers and website evidence at read time. Each successful refresh replaces the protocol section of the matching project's merchant snapshot and changes its revision. Feed comparisons, storefront observations, and consumer metrics retain their own evidence. The agent receives filtered results and has no MCP execution capability. [Test design and interpretation](commerce-protocols.md)

### Catalogue discoverability

The [paired experiment](../gtm_lab/plugins/ai_visibility/discoverability.py) runs four sequential searches on operator request. It stores one complete result under the project's merchant revision. The read-only tool joins it to reviewed exploratory ChatGPT answers by exact question at read time. The workspace and the analyst share the [same comparison](catalogue-discoverability.md). Opening an experiment or asking the analyst about it requires no live merchant access.

### Shopper intent

The [query plan](../gtm_lab/plugins/ai_visibility/query_plans.py) generates an allowlist of search terms for two controlled source questions. The [interpretation tool](../gtm_lab/plugins/ai_visibility/intent.py) keeps the wording, proposed task, operator review and catalogue observations distinct. The host writes reviews and complete runs separately under the project merchant revision. The analyst can only inspect them. [Experiment design and limitations](shopper-intent.md)

### Assistant retrieval simulation

The [offline replay](../gtm_lab/plugins/ai_visibility/retrieval.py) predicts orders from a frozen UK offer panel and the project’s query evidence. A separate matcher reads reviewed card roles, destinations and positions for the two exact ChatGPT tasks. Only the scorer compares the orders. The agent and interactive screen share these results. This retrospective analysis cannot write captures, promote lessons or advance the campaign baseline. See [design, product sources and validation](retrieval-simulation.md).

### Candidate discovery and comparison

The [candidate tools](../gtm_lab/plugins/ai_visibility/candidate_coverage.py) screen saved category and search links and include new project leads for review. The operator can fetch two fixed merchant categories or import more results. Only the reviewed panel determines admission and the monitoring shortlist. The forecast file preserves the original and expanded orders. Current project reviews supply the outcomes. [Candidate evaluation](candidate-discovery.md) tests the agent in disposable stores, including the distinction between retrospective and prospective results.

### Prospective simulation validation

The [validation report](../gtm_lab/plugins/ai_visibility/holdout.py) reads a sealed forecast file and current project reviews. It never reruns the ranker. The collection service stores validation observations under distinct slots with a forecast digest. This keeps them separate from campaign coverage, feedback and retrospective matching. The read-only agent tool and screen share scores. The screen can open the local answer and display the quoted names. The agent receives product IDs and link agreement without the observed text. See [the first wave](simulation-validation.md).

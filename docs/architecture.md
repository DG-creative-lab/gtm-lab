# Architecture map

Agency Agent Workspace is a local modular monolith. One installed plugin, AI Visibility, runs investigations across multiple brand projects. Grind is the bundled example. One local owner can see every project.

## Where changes belong

| Responsibility | Owner | Examples |
| --- | --- | --- |
| Harness | [harness](../agent_workspace/harness) | Model loop, plugin and store interfaces, execution budgets, memory selection and run events |
| Workspace | [workspace](../agent_workspace/workspace) | Workspace defaults, onboarding, project and conversation selection |
| Campaign | [campaigns](../agent_workspace/campaigns) | Validated brief, buyers, evidence plan, wording annotations, offer inputs and persisted snapshot loading |
| Knowledge base | [knowledge_base](../agent_workspace/knowledge_base) | Reference documents, source claims and evidence excerpts from the selected campaign |
| AI Visibility | [plugins/ai_visibility](../agent_workspace/plugins/ai_visibility) | Study, review, analysis, experiments, scoring and reporting guidance |
| Integrations | [adapters](../agent_workspace/adapters) | SQLite, model providers and SerpApi file parsing |
| User interface | [frontend](../frontend) | React workspace, plugin controls, chat and onboarding |

[Bootstrap](../agent_workspace/bootstrap.py) binds the selected snapshot to the installed plugin. [HTTP](../agent_workspace/server.py) and the [CLI](../agent_workspace/__main__.py) provide entry points. The server serves the Vite build from frontend/dist. The only browser source tree is frontend.

## Inside AI Visibility

- [manifest.yaml](../agent_workspace/plugins/ai_visibility/manifest.yaml) declares the plugin version, ordered skill list, tool descriptions and display labels. [Catalogue validation](../agent_workspace/plugins/ai_visibility/catalogue.py) checks tool IDs against the installed Python functions and validates the installed files at startup. The Plugins screen receives public metadata.
- [skills](../agent_workspace/plugins/ai_visibility/skills) contains shared instructions and nine short procedures. The model initially sees the directory and common rules. The harness adds selected procedures during the turn. Offline turns use [routing rules](../agent_workspace/plugins/ai_visibility/routing.py).
- [tools](../agent_workspace/plugins/ai_visibility/tools) binds seven read-only operations to the selected shopper and evidence. Only the host can write a reviewed capture or run a separate paid trial.
- [domain](../agent_workspace/plugins/ai_visibility/domain) validates captures, matches observation slots and prepares the evidence shown to a shopper.
- [experiments](../agent_workspace/plugins/ai_visibility/experiments) owns annotated wording comparisons, retest proposals and isolated shopper trials. [Evaluators](../agent_workspace/plugins/ai_visibility/evaluators) calculate fit, eligibility and reviewed coverage.
- [Visualisations](../frontend/plugins/ai_visibility/visualisations) render the structured results in React. The [review queue](../frontend/plugins/ai_visibility/ReviewQueue.tsx) records human judgements.
- [Fixtures](../agent_workspace/plugins/ai_visibility/fixtures) contains synthetic test input. [Example campaigns](../data/examples) are separate onboarding data. Real project data stays in the local database.

## Progressive skill discovery

The [shared harness](../agent_workspace/harness/skills.py) uses [Pydantic AI on-demand capabilities](https://pydantic.dev/docs/ai/capabilities/on-demand/). A plugin supplies a tuple of indexed skills and can link an evidence handler to a skill ID. A plugin without skills passes an empty tuple. The plugin owns domain-specific routing.

1. On startup the app validates and fingerprints each installed procedure. The index holds its declaration, location and digest. Client files and campaign inputs cannot register skills.
2. The first model request carries the common analyst instructions, skill IDs and short descriptions, plus the seven read-only tools and the framework loader. The model can request a listed procedure with **load_capability** before choosing an evidence tool.
3. For a straightforward comparison, the model calls the offer tool directly. The harness attaches competitive analysis to the next request with the result. That automatic load adds no request. A later request for presentation guidance can help frame a decision memo.
4. The harness reads each selected procedure once per turn and verifies its digest. A changed file interrupts the run until restart. An explicit load counts against the same four-call budget as evidence tools. It never grants extra operations or counts as an observation.
5. Activity shows the recorded trigger for each skill. The procedure text stays out of the activity record and subsequent turns start with a fresh selection. Prior answers are still subject to the existing memory rules.

Offline mode picks tools by the plugin's deterministic rules and exercises the same linked loads. Its answers come from tool results. The two skills without a linked tool, audience research and presentation, are available to the live model on request. The isolated shopper trial receives neither the catalogue nor analyst guidance.

The seven tools already execute inside the process. A separate command package would add another interface to maintain. Revisit one if other applications need independent access to these operations. Deferred skill text can reduce irrelevant context, while the catalogue and explicit requests add overhead. Measure actual provider usage before claiming cost savings.

## Follow a question

1. The operator opens a project and a chat. SQLite verifies that the chat belongs to the selected project. The host reads its snapshot and checks plugin activation before executing a turn.
2. For a wording question, the analyst can check sources and compare both variants with the same shopper and evidence. Policies enter the model as reference material. The skills and available operations come from the installation.
3. The harness records tool events and the host displays the result. An annotated change in fit leaves reviewed consumer coverage unchanged. A human must separately review a matching answer.
4. Repeating an operation with matching inputs replays the saved answer. A changed plugin revision conflicts with an old operation ID. Use a fresh operation and restate the question after an upgrade. Existing conversations remain readable. The agent only recalls turns with matching chat, model, route and plugin revision.

## Expanding the workspace

| Goal | What to change | How to verify it |
| --- | --- | --- |
| Investigate another brand today | [Create a project](onboarding.md) with its own brief, sources, shopper profiles and questions. Keep client inputs in the campaign snapshot. | Switch between the two projects. Check the brief, evidence, chat history and active tools for each. |
| Extend AI Visibility | Implement a tool handler, add the manifest entry and update the browser prompt, offline routing and tests. | Check the tool against both the Grind campaign and an unrelated brief with missing inputs. |
| Install a second service in future | Implement the [plugin contract](../agent_workspace/harness/ports.py), connect it in [bootstrap](../agent_workspace/bootstrap.py), add per-plugin activation and provide compatible inputs, checks and views. The current host still assumes AI Visibility in several places. | Run both services in one project. Disabling one should leave the other available. Check that neither recalls the other's answers or reminders. |
| Host multiple tenants in future | Define who owns each workspace, authenticate users and enforce membership on every read and write. Scope stored records, exports, credentials and [review history](observability.md) to the authorised tenant. | Test two tenants with overlapping project names. Attempt direct access using the other tenant's IDs, repeat after revoking membership and check that recall and operation replay respect the same boundaries. |

Restart the service after editing bundled skills. The revision includes campaign data, the manifest, analyst instructions and fingerprints of installed skills. Bump the manifest version for changes in code behaviour.

## Verification

The [discovery tests](../tests/test_discovery.py) cover selective disclosure, duplicate requests, revision changes, budget enforcement, concurrent turns and an unrelated synthetic plugin. The [plugin tests](../tests/test_plugin.py) exercise the nine skills, seven tools, malformed installations and revision isolation. [Workspace tests](../tests/test_workspace.py) cover an independent campaign, scoped history, disabled tools and access to the public catalogue. [Agent tests](../tests/test_agent.py) cover review integrity, model limits, operation replay and trial separation. Run `make check` from the project root. Live provider quality and production access controls are outside these checks.

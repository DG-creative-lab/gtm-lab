# Workspace knowledge and agent skills

A campaign can reuse an approved catalogue entry without reading another campaign's conversations. The person planning the work chooses the product. The agent can use the resulting snapshot and explain where each claim came from.

## Reuse a product

1. Open **Projects → Knowledge base → Add brand**. Save a brand and market, a profile and the commercial policy. Add each product or variant with a distinct name, catalogue ID, facts and optional public HTTPS sources. **Approve & save** creates version 1.
2. In **New project**, choose a saved brand and a catalogue product. Review the selection, enter the decision and complete the shopper and platform questions. **Use brief only** keeps this campaign independent of the library.
3. Check the suggested fields, commercial constraints and product details before approval. A conflicting brand, product or market needs resolution. A change to the library during review requires a fresh selection and preview.
4. In the new project ask “What commercial policy applies here?”, “Show the saved product and approved sources.” or “Discover sources for the selected product.” Inspect **Project brief** for the saved version and SKU.
5. Revise a profile when terms change. For example, a price claim allowed in version 1 can be withdrawn in version 2. New campaigns can use version 2. Existing campaigns still show the original policy, so check current approval before acting. Archiving removes an entry from the picker and preserves earlier snapshots and stored revisions.

## Where information belongs

| Information | Owner and lifetime | How the agent uses it |
| --- | --- | --- |
| Brand profile, catalogue, policy and research leads | Workspace owner, versioned per brand and market | A person selects one product for a campaign. The agent has no library browsing or editing tool. |
| Brief, shopper, notes and selected product | Campaign revision | Reconcile the approved scope with supplier notes. Ask before changing assumptions. |
| Platform answers and independently checked pages | Project evidence records | Count reviewed observations. A URL, policy or product description by itself cannot establish current stock, distribution or an AI recommendation. |
| Approved client procedure | Workspace, brand version, task and optional SKU | Load one matching advisory checklist before the first decision. |
| Workflow, examples and interpretation rules | Application release | Discover a procedure by its description and load the necessary guidance for the turn. |
| Prior answers and reviewed reminders | Existing chat and revision boundaries | Apply the existing memory rules. A chat cannot promote its own conclusions into the library. |

The [library port and models](../gtm_lab/knowledge_base/library.py) accept no tenant identifier. The host supplies a repository already scoped to the authenticated workspace. Hosted access currently means one PostgreSQL schema per reviewer. Local SQLite has one operator per database. Two people with separate reviewer codes do not share an organisation library. Separate roles, bulk feed ingestion, automatic refresh and historical rollback are outside this release.

The [relational adapter](../gtm_lab/adapters/relational.py) appends a version for each approved change. Hosted [migration 2](../gtm_lab/workspace/access.py) creates the table in existing schemas. The planner resolves the ID, version and SKU on the server, includes the selected snapshot in the campaign revision and checks freshness under the project write lock. Imports must match the current workspace record. A direct change to a policy or product in the import is rejected.

Live analyst chat can share the selected profile, policy, product and source links with the configured model. Only enter business material approved for that use. The shopper search receives the agreed question. The follow-up investigation uses the public subject, question, accepted result and public evidence. An approved URL is a research lead. Saving it grants no network permission and cannot trigger a page request. Policy text guides the analyst and has no authority to change tool permissions or authorise spending.

## Skill architecture review

The original harness already deferred procedures. Some descriptions were short topic labels stored separately in the manifest, and two procedures covered adjacent parts of one coverage task. The revised layout follows the [Agent Skills format](https://agentskills.io/specification) for folder names, YAML metadata and linked resources. The [OpenAI plugin guide](https://developers.openai.com/plugins/build/skills) informed the choice of workflow boundaries and when to use references.

| Decision | Reason |
| --- | --- |
| Combine source discovery and verification under [digital coverage](../gtm_lab/plugins/ai_visibility/skills/digital-coverage/SKILL.md) | Both answer where the selected product is represented. [Search guidance](../gtm_lab/plugins/ai_visibility/skills/digital-coverage/references/discover-sources.md) prepares leads. [Verification guidance](../gtm_lab/plugins/ai_visibility/skills/digital-coverage/references/verify-coverage.md) interprets reviewed evidence. Each tool still returns its own result. |
| Combine brief review and research scope | Read the approved brief first. Resolve gaps or conflicting documents within the same procedure. Campaign planning remains separate because it produces a test plan. |
| Combine measurement and capture planning | Identify missing observations and hand the operator the next unanswered prompt in one sequence. |
| Combine copy testing, intervention design and retest planning | A proposed change needs a way to disprove its effect. Only the pilot simulation tool loads the extra paired checks. |
| Keep representation analysis and coverage separate | A policy can establish which claims a brand approves. A dated observation is needed to show what a seller displayed. |
| Keep simulation and validation separate | Designing a model and judging a frozen prediction use different inputs. Changing a prediction after reading the outcome would invalidate the test. |
| Keep the four specialist research procedures scoped to their missions | The planner, programme, source selector and destination investigator have distinct budgets and completion rules. Ordinary chat should only see relevant tools. |

See the [merchant challenge](merchant-challenge.md) for the comparison of prior, lean and disabled skills.

The [multi-step trial](investigation-comparison.md) evaluates what the planner checks after each result. [Workspace procedures](workspace-procedures.md) let a reviewer approve a client-specific method for reuse across campaigns.

### How instructions reach the model

1. The [catalogue](../gtm_lab/plugins/ai_visibility/catalogue.py) registers stable internal IDs, labels and tool bindings. Each package supplies its own name and trigger description. Internal underscores map to hyphens in the directory name. The installer validates the package and fingerprints bodies and linked files at startup.
2. A regular chat starts with the common analyst instructions, available tool definitions and short skill descriptions. The general campaign catalogue is a subset of the pilot catalogue. The four specialist missions select their procedures separately.
3. A model can request a procedure with `load_capability` or invoke a linked tool directly. The [harness](../gtm_lab/harness/skills.py) supplies the procedure with the tool result on the next request. An explicit load spends a tool call.
4. A Markdown link such as `references/verify-coverage.md` binds a reference to `verify_coverage` within that skill. Only the matching tool activates that reference. No additional model request or filesystem tool is needed. Each reference loads once per turn. A changed file requires a restart.
5. The trace records skill and tool identifiers. Reference bodies stay out of the trace. The next turn starts with a fresh selection.

This is a restricted implementation of the package format. The app uses trusted local Markdown, a 180-character description limit and direct tool-linked references. It has no general script runner or user-installed packages. A different harness would also need bindings for GTM Lab's tools.

### Verification

The [two-brand trial](knowledge-evaluation.md) compares the offline reports with three live commercial decisions and tests the same SKU across separate workspaces.

[Discovery tests](../tests/test_discovery.py) inspect the actual messages sent to a scripted model, including a verification-only task and the next turn. [Plugin tests](../tests/test_plugin.py) reject invalid metadata and mismatched tool links. [Workspace tests](../tests/test_workspace.py) cover reuse, stale selection, conflicting scope, tampering and archival. [Hosted tests](../tests/test_hosted.py) exercise database upgrades and isolation. The [browser test](../frontend/hosted.test.mjs) takes a new catalogue product through planning and a stubbed investigation. These checks verify routing and information boundaries. Measuring whether a live model chooses better procedures requires a separate comparison.

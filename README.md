# GTM Lab

GTM Lab helps ecommerce teams investigate where a shopper loses the path from an AI recommendation to the right product. Its first plugin, **AI Visibility Scan**, follows a question through the shortlist, seller listing and selected variant. The agent proposes a test, explains the evidence and leaves approval with the team.

The bundled example asks whether UK shoppers looking for Grind decaf pods reach the right blend. You can also start with another brand’s brief. This is an independent interview prototype, unaffiliated with DEPT® or Grind.

[Run locally](#run-the-demo) · [Explore Grind](docs/grind-walkthrough.md) · [Start another campaign](docs/onboarding.md) · [Architecture](docs/architecture.md) · [Hosted workspaces](docs/hosted-workspaces.md)

## Run the demo

Use Python 3.14, uv, Node.js 22.12+ with npm, and curl. From the repository root run

```sh
make setup
make demo
```

Open [the local demo](http://127.0.0.1:8774/). It starts offline with its own database at `.local/demo.sqlite`. No API key is needed. The offline agent matches questions to tools and returns their results. You can also inspect saved evaluations without spending credits.

**First visit.** Open [Shortlist](http://127.0.0.1:8774/?lead=shortlist), follow **Buying link**, then open **Decision**. Compare the blend the AI recommended with the saved destination and try a different feed URL. The [Grind walkthrough](docs/grind-walkthrough.md) separates the recorded case, live checks and local simulations.

Setup installs locked dependencies, builds the frontend and verifies about 23 MB of [MiniLM files](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). Run `make semantic-model` to repair a missing copy. Matching runs on the application server and falls back to keywords if the model is unavailable.

## Run a campaign

1. Open **New project** and [enter a brief](docs/onboarding.md). For repeat work, first save a brand, product, market and commercial policy under **Projects → Knowledge base**. Choose that product to pin its version to the campaign.
2. Confirm the audience, shopping behaviour and unbranded question. Choose ChatGPT Search, Meta Muse or Google AI Mode. Approval saves the plan. The chat model and the platforms you measure are independent choices.
3. Open **Project brief → Campaign evidence** and choose the evidence source.

| Source | How to use it | What the result means |
| --- | --- | --- |
| Web search | Connect OpenRouter through the popup. Confirm one paid request, inspect the text and citations, then accept or exclude it. | A model’s answer using web search. The same question for the same shopper shares one experiment across platforms. A brand name match alone cannot establish endorsement. |
| Observed answer | Use the exact question on the chosen platform. Paste the redacted first answer, record session details and review the finding. | Only this step adds an observation to the planned consumer baseline. |
| Copy simulation | Compare two drafts against one required phrase locally. | A literal wording check. It cannot estimate ranking or sales. |

Once you accept a web answer, **Run paid investigation** checks its cited listings, seeks the target product separately and proposes a controlled test. The report distinguishes direct merchant reads from model interpretation and highlights unresolved offers. It does not change the baseline or publish any intervention. See the [investigation guide](docs/evidence-investigation.md) for the budget, safeguards and first evaluation.

Choose **Discuss findings** and send the drafted question. Offline analysis uses saved findings at no cost. A connected live analyst uses separate paid requests. Ask “Where does this data come from?” to return to the evidence. The recorded Grind study and its specialist catalogue rules remain separate.

## How the agent learns

| What to keep | How to use it | Boundary |
| --- | --- | --- |
| [Brand knowledge](docs/workspace-knowledge.md) | Reuse a profile, product catalogue, policy and approved research leads. | A project retains its approved snapshot. A source link still needs verification. |
| [Procedures](docs/workspace-procedures.md) | In a linked project, use **Draft procedure**, review the steps, stopping rule and exceptions, then approve. | Later campaigns can retrieve one relevant procedure for that brand version and product. Close matches prompt a choice. |
| [Review feedback](docs/observability.md) | Mark an answer **Needs revision** or approve a method reminder. | Matching later turns in the same chat can use approved reminders. No model retraining occurs. |
| [Research progress](docs/multi-objective-research.md#resume-a-saved-investigation) | Resume an investigation and check changed or deferred questions. | The operator starts each run. Saved checks retain their original evidence. |

In the [paired live trial](docs/workspace-procedures.md#paired-analyst-trial), the analyst reached the correct commercial decision in all six cases with and without procedures. Only two of five applicable answers made team ownership explicit. In a [follow-up with reviewed teams](docs/workspace-procedures.md#ownership-and-exception-follow-up), all five did. The matcher also withheld a procedure that excluded marketplace sellers.

## Workspaces and connections

| Mode | Entry point | Persistence and access |
| --- | --- | --- |
| Local demo | `make demo` | Separate SQLite database. Offline by default, with optional visitor-funded analysis. |
| Personal | [`make run`](http://127.0.0.1:8773/) | Local SQLite. An owner-only, Git-ignored `.env.local` containing `OPENAI_API_KEY` can enable the owner’s paid connection by default. |
| [Disposable visitor](docs/mvp-demo.md) | `make pilot` with `GTM_DEMO_PASSWORD` | Shared entry password, separate temporary sessions. Offline only. |
| [Returning reviewer](docs/hosted-workspaces.md) | Hosted build and individual access code | PostgreSQL schema per reviewer. Optional personal model connection. Signing out retains the workspace. |

Keep local servers private. Anyone with access can read local chats and use enabled connections. The personal database is `.local/workspace.sqlite` or the legacy `.local/grind.sqlite`. Keep databases, keys, raw captures and provider exports out of Git. A hosted reviewer can access every project in their own workspace. Shared team roles and additional service plugins are future work.

Use **Choose analyst model** for local connections. Local chat accepts an OpenAI or OpenRouter key held in tab memory and sent to the loopback server with each live turn. You can also authorise OpenRouter in a popup. Disconnect or reload to return to offline analysis in the demo. Never paste a key in chat. [Connection and billing details](docs/hosted-workspaces.md#connect-a-model) cover OpenRouter authorisation, manually entered keys and expiry. Live analysis can send campaign materials, selected guidance, tool results and recent turns to the provider. Use approved inputs only. Set a provider spending limit. Explicit public-page checks can contact websites even with the offline planner.

## Development

The [architecture map](docs/architecture.md) explains the Python harness, plugin, tool adapters, React interface and storage. Run `make build` after frontend changes and restart the server after editing Python or bundled skills.

For browser tests install Chromium with `(cd frontend && npx playwright-core install chromium)`. After setup, run `make check` and then `make smoke`. The smoke test serves the compiled frontend from FastAPI, records and reopens a reviewed answer in temporary SQLite, and checks that the offline agent can find it. It uses synthetic data and needs no provider credentials. See [CI](.github/workflows/pr-checks.yml) for the change filters and [hosted verification](docs/hosted-workspaces.md) for PostgreSQL and browser tests.

### Command line

```sh
.venv/bin/python -m gtm_lab --db .local/rehearsal.sqlite ask 'Test clearer wording' --case B
.venv/bin/python -m gtm_lab --db .local/rehearsal.sqlite history
.venv/bin/python -m gtm_lab --db .local/rehearsal.sqlite import-serp /path/to/google-ai-mode.json
```

The importer reads a saved SerpApi export without fetching data. Imported records remain pending in **Evidence**.

<details>
<summary>Optional paid CLI calls</summary>

The CLI reads `OPENAI_API_KEY` or `OPENROUTER_API_KEY` from the process environment. Both commands accept either provider. Review the inputs first. The analyst receives the selected context and tool results. The shopper pair receives isolated synthetic profiles and product text.

```sh
.venv/bin/python -m gtm_lab --db .local/private.sqlite ask 'Check the sources' --provider openai --operation analyst-001 --allow-paid
.venv/bin/python -m gtm_lab --db .local/private.sqlite pair --provider openrouter --case C --depth summary --operation trial-001 --allow-paid
```

Reusing an identical operation in the same database returns the saved outcome. Investigate interrupted calls before authorising another operation.

</details>

## Design history and attribution

[Original research](docs/research.pdf) · [Design rationale and alternatives](docs/design-background.md) · [Campaign study proposal](docs/visibility-campaign.md) · [Evaluation reports](docs/observability.md#evaluation-reports)

The interview interface references [DEPT UK](https://www.dept.global/en-uki/) and uses its [logo](https://www.dept.global/wp-content/uploads/2025/10/logo-dept.svg). The mark belongs to DEPT®. Inter is served locally via Fontsource. Review the brand assets, research and saved examples before public release.

# GTM Lab

*An experimentation and automation engine for go-to-market engineering.*

Customer journeys are becoming part human, part agent. GTM Lab helps teams understand how those journeys are changing, experiment with ways to influence them, measure what works and turn validated methods into repeatable client services.

The platform brings together agents, domain-specific skills, research tools, controlled experiments, evaluation and memory within a shared, extensible architecture. Today these capabilities support one installed plugin, with additional services planned.

**AI Visibility Scan** is the first offering. The [Grind discovery brief](data/examples/grind-discovery.md) is the first pilot. It asks whether AI assistants recommend a product to the people it suits. Recommending the same coffee pods to two different shoppers can help one and mislead the other.

**Current scope** — One installed plugin supports multiple projects. Local owners use SQLite. Invited reviewers can return to separate hosted PostgreSQL workspaces. This interview prototype explores how an agency such as DEPT® could deliver services across brands. The project is independent of both DEPT® and Grind.

[Private demo and release plan](docs/mvp-demo.md) · [Delivery checkpoint](docs/implementation-plan.md#delivery-checkpoint--18-december-2026) · [Run the demo](#run-the-demo) · [Add a campaign](docs/onboarding.md) · [Architecture](docs/architecture.md) · [Evaluation and memory](docs/observability.md) · [Original research](docs/research.pdf)

## Collect evidence for a new product

Start a new project and enter the brand, product, market, audience, buying behaviour and goal. Add or draft an unbranded shopper question, select ChatGPT Search, Meta Muse or Google AI Mode and approve the plan. In the local demo or invite-only hosted workspace, open **Project brief → Campaign evidence**.

| Source | How to use it | What the result means |
| --- | --- | --- |
| Web search | Connect OpenRouter through the popup. Confirm one paid request, inspect the text and citations, then accept or exclude it. | A model’s answer using web search. The same question for the same shopper shares one experiment across platforms. A brand name match alone cannot establish endorsement. |
| Observed answer | Use the exact question on the chosen platform. Paste the redacted first answer, record session details and review the finding. | Only this step adds an observation to the planned consumer baseline. |
| Copy simulation | Compare two drafts against one required phrase locally. | A literal wording check. It cannot estimate ranking or sales. |

Once you accept a web answer, **Run paid investigation** checks its cited listings, seeks the target product separately and proposes a controlled test. The report distinguishes direct merchant reads from model interpretation and highlights unresolved offers. It does not change the baseline or publish any intervention. See the [investigation guide](docs/evidence-investigation.md) for the budget, safeguards and first evaluation.

Choose **Discuss findings** and send the drafted question. Offline analysis uses saved findings at no cost. A connected live analyst uses separate paid requests. Ask “Where does this data come from?” to return to the evidence. The recorded Grind study and its specialist catalogue rules remain separate.

## Plan a visibility campaign

Open **Projects → Knowledge base** to save a brand profile, market, commercial policy, product variants and approved research leads. In **New project**, choose a saved brand and product or use the brief alone. Approval saves that version with the campaign. Later edits apply to future selections. In linked projects, use **Draft procedure** to teach the agent a [reviewed client workflow](docs/workspace-procedures.md). Subsequent campaigns can find an approved procedure from a differently worded question. When several match, choose one in chat and review the message before sending. See [workspace knowledge and agent skills](docs/workspace-knowledge.md) for the workflow, data boundaries and skill architecture review.

Follow the [Grind workflow](docs/visibility-campaign.md) from a campaign brief to a matched retest. Open the [interactive walkthrough](docs/visibility-walkthrough.html) locally in a browser to explore how the available evidence changes the decision. The [collection guide](docs/visibility-platforms.md) covers ChatGPT Search, Meta Muse, a personal dot and Google AI Overviews.

The proposed pilot includes [ChatGPT](data/pilots/grind-chatgpt-v1.json) and [Muse](data/pilots/grind-muse-v1.json) queues for import as separate projects. These are empty study plans. The bundled demo below retains its original 24-slot design.

## How the platform fits together

| Layer | What it provides | What changes for the next client or service |
| --- | --- | --- |
| [Workspace](gtm_lab/workspace) | Projects, conversations and plugin activation | Create a project for each campaign. One owner can see every project. |
| [Campaign](gtm_lab/campaigns) | A validated snapshot of the brief, reference material, shoppers, offers and study plan | Supply a new brief or import JSON. A brand needs no code changes. |
| [AI Visibility plugin](gtm_lab/plugins/ai_visibility) | 16 shared read-only tools, 38 tools and 35 skills with the pilot, scoring rules and [reports](frontend/plugins/ai_visibility) | Share the same methods across brands. A new service needs its own methods and integration with the host and UI. |
| [Agent harness](gtm_lab/harness) | Tool execution, on-demand skills, run limits, traces and memory | Reuse the execution loop and review process across services. |

In **New project**, add optional **Client notes** beside the brief. Use labels such as `Product: Trail tent` and `Market: Norway`. Review the suggestions before approving the plan. Ask the analyst “Check the research scope against my client notes” to see which details are confirmed, which conflict and what still needs a decision. [How research uses client data](docs/architecture.md#research-across-client-projects) covers provider access, permissions and the Grind pilot boundary.

**Shared team workspaces are planned.** Each hosted reviewer has an isolated workspace and can access all projects within it. The local operator retains access to every local project. Before teams share a client workspace, add membership and role checks for each read and write, including evidence, chats, reviews and memory. See the [architecture map](docs/architecture.md#expanding-the-workspace).

## Run the demo

Use uv, Python 3.14 and Node.js 22.12+ with npm. From the repository root, run the following commands.

```sh
make setup
make check
make demo
```

Setup uses curl to fetch and verify about 23 MB of [MiniLM assets](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) once. Run `make semantic-model` to repair a missing local copy. Procedure matching runs locally, including on the hosted server. If inference fails, chat flags the fallback to keyword matching. See [how recall works](docs/workspace-procedures.md#how-recall-works).

Open [the local demo](http://127.0.0.1:8774/). It starts offline with its own database at `.local/demo.sqlite`. No API key is needed. The offline agent matches questions to tools and returns their results. You can also inspect saved evaluations without spending credits.

### Pull request checks

The [PR workflow](.github/workflows/pr-checks.yml) checks the candidate merge into main when a PR opens, updates, reopens or is edited. This includes retargeting to main. Documentation-only changes skip dependency installation. Python test and evaluation changes run the Python suite. Frontend changes build and smoke-test the workspace and verify the extracted visitor package. Public evaluation snapshots, backend runtime, Python dependencies and shared configuration run both sets of checks.

After dependencies are installed, run `make check` and then `make smoke` locally. The smoke test serves the compiled frontend from FastAPI, records and reopens a reviewed answer in temporary SQLite, and checks that the offline agent can find it. It uses synthetic data and needs no provider credentials.

### Returning reviewers

Use [hosted workspaces](docs/hosted-workspaces.md) for an invited review across visits. A personal access code restores that reviewer's projects, evidence and chat history after sign-out or a server restart. The hosted service uses PostgreSQL and starts offline. Reviewers can choose **Connect AI** and approve OpenRouter in a popup or supply their own OpenAI API key for live analysis of saved evidence. A separate, confirmed OpenRouter search can generate a web experiment for an approved question. Consumer platform answers still need manual collection. The [Render configuration](render.yaml) expects a separate Neon database. Local development needs no hosted credentials.

### Private visitor demo

For a guest, set a generated `GTM_DEMO_PASSWORD` and run `make pilot` after setup. Open [the local sign-in page](http://127.0.0.1:8780/). Each sign-in starts an isolated offline workspace that resets on sign-out or after two hours. The shared password is for a small invited trial with public data. Run `make pilot-bundle` to build and test `.local/gtm-lab-pilot.tar.gz` separately from the operator checkout. The [MVP release checklist](docs/mvp-demo.md) covers the package contents, release review, hosting and user test.

Choose **Explore shopper occasions · Recorded study**, then **Send message**. Switch between ChatGPT Search, Meta Muse and Google AI Mode. Compare the first Grind blend with the explicit pick in each round. This replay uses a separate 48-response experiment. The morning comparison is a proposal. A completed occasion project uses its own reviews.

### Walk through the ecommerce decision

The [guided Grind case](http://127.0.0.1:8774/?lead=shortlist) opens on a fresh demo. It works without a research database from an earlier session.

1. **Shortlist** — Compare the first three organic results for two versions of the same UK shopper question. Switch to **Evening coffee** to see why home composting alone cannot explain the result. Four recorded answers from 17 December 2026 cannot establish a visibility rate.
2. **Buying link** — Follow the recommendation to its saved destination. Compare the shared page with the Decaf variant in HTML recorded the next day. What the shopper actually saw remains an open question. Product links open today’s external pages.
3. **Decision** — Try a hypothetical feed URL. Check who should act, what to test and when to stop. **Download case brief** saves the observations, selected scenario and proposed checks locally. The actual merchant export is still missing.

**Ask about this case** drafts a question for a chat limited to the recorded example. Send it to see the answer. The offline route covers shortlists, links, the test and the limits of the evidence. Follow-ups stay in the case. Choose **New project chat** to leave it.

[My project](http://127.0.0.1:8774/?lead=project) shows the current shopper, reviewed coverage and next action. Switch to Vertuo to explore a wrong-machine control. The guided observations never fill planned slots. Other projects open directly on their own evidence. Expand **Analysis tools** for individual modules.

To repeat the desktop and mobile walkthrough against a temporary database, run `node --test frontend/lead.test.mjs` after building the app, with Playwright Chromium installed.

### Which AI platforms supply the evidence?

Open [AI platforms](http://127.0.0.1:8774/?platforms=1) from the scan, project brief or sidebar. The guide shows four historical ChatGPT Search answers. The bundled project plans 12 ChatGPT Search and 12 Google AI Mode answers. The counts for other observations appear separately.

1. **Choose platforms** — To change the mix, choose **Plan with Meta Muse** or **Choose platforms for a new project**, then **Review scope**. Select one or more platforms, check the first shopper question and approve the plan. The original campaign stays intact.
2. **Collect** — Approval prepares questions locally. Open **Planned questions** or **Exploratory questions** for the chosen platform. For manual collection, run the exact question in an authorised session and paste the redacted first response and links. In the local UK decaf study, Google tasks also accept a matching UK English SerpApi export or an explicit live request using your own key.
3. **Review** — Check the matches and save a finding. Only reviewed planned consumer answers advance baseline coverage. **Ask about [platform]** summarises the selected source across the project’s shoppers. The chat model setting controls analysis. Changing it never collects shopper responses.

The header follows the displayed case, project or collection task. **Resume a chat** reopens an earlier conversation with its own evidence scope. Refresh restores the queue selection, case step and hypothetical feed choice. Keep unsaved edits separately. See [collection methods and limits](docs/response-collection.md).

### Compare recommendations across platforms

Open **Platforms & sources** in a project with questions planned on at least two consumer platforms. Expand a shopper question to check the wording. Expand a platform row to inspect the product names, seller links and review flags. **Compare in chat** prepares an evidence question for the current project. The agent can use this tool offline.

Only complete sets with the same shopper, wording and repeat number enter the comparison. The summary counts recorded top-three appearances, explicit picks and verified offers among suitable shoppers. The controls have their own filter. [Evidence rules and pilot evaluation](docs/cross-platform-recommendations.md)

### Repeat the experiment

In **Platforms & sources**, open **Plan a replication**. Check the two questions, choose an even number of rounds and set one sign-in condition. Creating the study opens a separate project with an ordered queue. Use **Ask about confidence** to interpret the paired results. The default four rounds for the three-platform Grind pilot require 48 fresh answers, including the machine controls. [Replication protocol and confidence estimates](docs/cross-platform-replication.md)

After collection, use **Which recommendations match a listing?** to check new merchant variants and replay the original recommendations. **Ask about these matches** connects conflicting cards and variant links to prioritised experiments. [Catalogue reassessment and hypotheses](docs/catalogue-reassessment.md)

In the replication project, open **Experiment selection** or ask **Do Grind’s links open the right decaf blend?** The agent ranks supported links, explains which tests it deferred and reports any saved checks. Public visits require separate approval. [Variant landing protocol and first results](docs/hypothesis-validation.md)

After a landing check, choose **Diagnose the storefront locally** and send the question. Compare the initial product fields with simulated startup and final selections. Switch the incoming link and saved blend to explore [why a decaf link might display House](docs/storefront-diagnosis.md). This replay uses local evidence only.

Choose **Test a local repair** in the diagnosis or under **Experiment selection**. Try Dark Decaf with House Decaf saved, then open the shared page. Compare partial changes and inspect [regression checks for all 21 ten-pack blends](docs/blend-repair.md). The preview leaves the live storefront and project evidence unchanged.

Choose **Estimate commercial impact** to [replay a frozen study against the proposed repair](docs/commercial-impact.md). Compare correct blends by platform, change the saved preference and inspect each excluded recommendation before choosing a campaign test.

Choose **Compare Torrié and optimise citations** to [check rank, preference and citation evidence](docs/variant-citations.md). Inspect both decaf product drafts and simulate what would happen if each platform adopted exact variant links.

Choose **Product content and recommendation experiments** to [compare certification placement and purchase clarity](docs/product-content-experiments.md) in a local review or prepare a separate study of the after-dinner wording.

### Try the Grind campaign

Start with **Prioritise research questions** in a [new chat](http://127.0.0.1:8774/?new=1) or **Brief**. Choose a shopper and send the draft to turn the brief into [ranked research objectives](docs/research-objectives.md). Inspect the evidence behind each question, what would resolve it and which checks can proceed. The plan uses saved evidence only. Individual checks open as separate drafts.

Choose **Prepare combined run** on a current plan to [investigate multiple questions together](docs/multi-objective-research.md). The follow-up defaults to saved evidence. Up to four checks are shared across all ready questions. A public page allowance lets even the local planner contact eligible sites when you send.

To continue later, open **Return to saved research** or reopen the chat. The [research checkpoint](docs/multi-objective-research.md#resume-a-saved-investigation) identifies new, changed and deferred questions. **Resume research** drafts a saved-evidence turn. Earlier checks stay linked to their original report. No public page requests run on resumption.

Choose **Plan and run campaign checks** in a new chat or in **Brief**. Select the shopper and model, then send the request. [Autonomous planning](docs/autonomous-campaigns.md) executes one read at a time and shows how the remaining plan changes. Offline mode uses a local policy. Live mode uses the selected provider. This mode applies to one turn.

For a fresh check of the UK ten-pack, open [Merchant readiness](http://127.0.0.1:8774/?merchant=1) and choose **Research live product links**. Sending the draft starts [one research run](docs/autonomous-research.md) with up to four public Grind page requests, even with the local planner. [Inspect the saved trial](http://127.0.0.1:8774/?evaluation=research) without contacting Grind or a model.

Open **Brief → Review campaign in chat** and send the question to [review the campaign end to end](docs/campaign-orchestration.md). The offline coordinator checks the current evidence, identifies a stopping point and names the next owner. Open the workflow to inspect the checks behind the decision. A new review uses the latest project records.

[Open the UK discovery brief](http://127.0.0.1:8774/?plan=grind) or start a new chat in the bundled project and ask **“How can we improve AI visibility for Grind?”** Guided setup works offline. Supply the market, product, audience and buying behaviour, then choose which experiences to study. Review the digital coverage map and hypotheses before approving the project.

Open **Brief → Discuss the plan** and send the suggested question. The agent identifies what to verify first. The source map lists research tasks. Approval saves the campaign and any initial review slots without contacting a platform or publishing an edit.

### Find the product in the UK

Open [Digital coverage](http://127.0.0.1:8774/?discovery=1) in the bundled project or use **Explore digital coverage** from a new UK Grind decaf campaign. Review the dated evidence, run **Check public pages**, then ask where the pods are sold and discussed. Public checks use a bounded list of websites. **Find & add sources** supports manual search, results files and an optional single SerpApi query with your own key.

Choose **Select research sources** in Digital coverage or Brief to check the House Decaf ten-pack barcode across retailers. Review the draft before sending. Even the local planner can request up to four public pages across Waitrose, Peeko, Ocado and All Decaf. [Review the saved evaluation](http://127.0.0.1:8774/?evaluation=selection) without external traffic.

[How discovery works](docs/digital-coverage.md) · [First UK scan](data/pilots/grind-uk-coverage-v1.json)

### Compare listings

Open [Product matching](http://127.0.0.1:8774/?products=1) from **Digital coverage → Compare products**. Compare Waitrose with Ocado, then choose Peeko as the second seller. Try the two Grind letterbox variants to isolate a blend change or compare House decaf across the letterbox and bulk boxes. Read the [identity rules and evidence](docs/product-identity.md).

### Collect AI responses

Open [AI responses](http://127.0.0.1:8774/?responses=1). Choose a planned question or try a generated shopper scenario. Check the first answer against the reviewed catalogue, distinguish paid cards and citations from organic recommendations, then ask **“Inspect reviewed AI responses”**. The [collection guide](docs/response-collection.md) covers personal assistant consent, Google imports, optional live SerpApi searches and what counts towards the baseline.

From **Records → Linked offers**, check newly cited pages, review the variant evidence and compare [original and current matches](docs/response-collection.md#follow-an-answer-into-digital-coverage). Catalogue updates leave the observation and its rank intact.

### Compare competing recommendations

Open [Competitors](http://127.0.0.1:8774/?competitors=1) for a UK Grind decaf project. Compare Torrié with Grind House Decaf, open a shopper row to see the reviewed answer, and inspect the evidence behind each proposed test. Ask **“Why did ChatGPT prefer Torrié?”** or **“What hypotheses can we test?”**. [Evidence and test design](docs/competitor-intelligence.md)

Open [the ranked hypotheses](http://127.0.0.1:8774/?competitors=hypotheses) to see the reviewed answer, rival explanation, measurement and decision rule for each test. Ask **“Which hypothesis should we test first?”** The [method and model evaluation](docs/hypothesis-prioritisation.md) explain why the Grind demo starts with blend selection.

### Check product representation

Open [Campaign decision](http://127.0.0.1:8774/?decision=1) to review a staging brief with owners, evidence and six paired checks when the impact comparison is supported. The archived search records lack affirmative claim evidence, so the initial brief is unavailable until that evidence is confirmed. The [operator guide](docs/campaign-decisions.md) covers approval, deferral, rollback, handoff exports and post-change review. Ask **“Review our campaign decision and next steps.”**

Open [Intervention impact](http://127.0.0.1:8774/?impact=1) to compare 15 proposed changes and combinations with the shared-link baseline when the fixed campaign constraints and product claims are confirmed. The archived search records contain mentions only, so the comparison is withheld until affirmative evidence is available. Ask **“Which intervention should we test first for Grind House Decaf?”** The [simulation guide](docs/intervention-impact.md) explains the paired cases, effort assumptions and reasons to hold a proposal back.

Open [Merchant readiness](http://127.0.0.1:8774/?merchant=1) to compare the UK Grind House Decaf and Torrié ten-packs. Inspect the product markup and HTML purchase targets, refresh the three public pages or compare authorised CSV and TSV exports. Ask **“Compare Grind and Torrié merchant readiness.”** The [guide](docs/merchant-readiness.md) includes a synthetic example and evidence limits.

### Inspect an agent-facing catalogue

Open [Commerce protocols](http://127.0.0.1:8774/?protocols=1) and ask **“What product data can an agent retrieve through Grind’s UCP catalogue?”** Compare a UK search with a default request, an explicit blend selection and an exact variant lookup. The [guide](docs/commerce-protocols.md) explains the test profile and how to repeat these reads. The default view works offline.

### Test whether a shopper preference changes catalogue results

Open [Discoverability](http://127.0.0.1:8774/?experiment=1) and ask **“How did compostability change Grind’s UCP results compared with ChatGPT?”** Trace the 10 Pod Box across both first pages, check whether House Decaf appears inside it and open each matching reviewed ChatGPT answer. The [experiment guide](docs/catalogue-discoverability.md) covers the saved results and how to repeat the four searches.

### Inspect the shopper’s intent

Open [Shopper intent](http://127.0.0.1:8774/?intent=1) and ask **“Which requirements get lost when we rewrite the shopper question?”** Compare six pairs of live catalogue results, inspect the original wording, and review the proposed task. The [method and findings](docs/shopper-intent.md) explain why first place can still leave a shopper with an unsuitable link.

### Replay the two ChatGPT shortlists

Open [Retrieval simulation](http://127.0.0.1:8774/?simulation=1) in the project containing both reviewed answers. Ask **“Which retrieval strategies come closest to reproducing both ChatGPT answers?”** Inspect six ranking rules, switch to retrieval depth and check how many query pairs agree at each cutoff. The [method and limitations](docs/retrieval-simulation.md) explain why several approaches can fit the same observations. Projects without both answers can explore predictions without receiving a score.

### Validate the forecasts

Open [Validation](http://127.0.0.1:8774/?validation=1) and ask **“How well did our frozen strategies predict the new ChatGPT recommendations?”** Compare the six rules with four first answers. The preselected rule matched 4/12 ranks. Seven positions featured products outside the panel. [See the questions, results and scoring limits](docs/simulation-validation.md). A fresh project shows the questions and waits for its own reviews.

### Discover competing offers and compare coverage

Open [Candidates](http://127.0.0.1:8774/?candidates=1) to see a four-offer monitoring list and compare the original and expanded catalogues. Ask **“Which competitors should we track for the UK ten-pack?”** or **“Does expanding the catalogue improve predictions for ChatGPT?”** In Digital coverage choose **Find & add sources** to run category checks or try unbranded queries. Read [the method, live agent evaluation and fresh pair](docs/candidate-discovery.md).

Run `.venv/bin/python -m evaluations.candidate_agent` for three isolated offline checks. The default suite makes no paid calls.

### Explore a possible intervention

Switch back to the original **Grind · UK decaf pods** example for this separate [worked case](data/examples/grind.json).

**Should Grind ask Ocado to clarify which machines its decaf pods fit?** The example compares “Nespresso compatible” with a proposed edit, “Fits Nespresso Original machines. Does not fit Vertuo.”

Ask these questions in order in the same chat. Open the tool results to compare the short summary with the full listing and manufacturer guidance.

| Ask | Expected result using only the summary |
| --- | --- |
| Would clearer wording help an Original owner choose Grind? Test the proposed copy. | Unclear → Fits |
| What about a Vertuo owner? | Unclear → No fit |
| What about an unknown machine? | Ask → Ask |

With the full listing and brand guide, both versions lead to the same decision for each shopper. The test uses supplied annotations. Verify the exact retail pack and current price before proposing a change.

Now ask **“How often do ChatGPT and Google recommend Grind?”** A fresh project shows **0 of 24 planned answers reviewed**. Recommendation frequency is still unknown. The [capture plan](data/plan.csv) covers four shopper situations, two surfaces and three repeats. Only a human-reviewed consumer answer in **Evidence → Capture queue** counts. Each reviewed slot locks on save. Simulations, imported provider records and agent evaluations stay separate.

### Try a second brand

Choose **New project → Advanced setup / JSON → New client brief**, or import the [sample headphones campaign](docs/onboarding.md#example-import). Ask what the sources say about compatibility. The same plugin now works from the new brief and flags gaps in the data. Switch projects to return to Grind’s chats. Use **Plugins** to change activation for the selected project.

## Review decisions and memory

Open **Evaluation** under an answer to see the tools, skills and checks behind it. **Needs revision** excludes that answer from direct recall. A reviewer can also approve a predefined method reminder, such as checking matched pairs before claiming improvement. A later live turn can reuse up to two reminders when the chat, shopper, model, route and campaign/plugin revision match.

The reviewer decides which methods to reinforce. The system never promotes a generated conclusion into an instruction. [Evaluation and memory](docs/observability.md) explains how reviews, withdrawals and recall work.

| In the local demo | What to inspect |
| --- | --- |
| [Research restart](http://127.0.0.1:8774/?evaluation=resume) | [Saved investigation](docs/multi-objective-research.md#resume-a-saved-investigation) with a synthetic feed update and a deferred baseline check |
| [Combined research](http://127.0.0.1:8774/?evaluation=programme) | [Grind ten-pack](docs/multi-objective-research.md) showing how a blocked listing and a link mismatch changed the plan twice |
| [Research objectives](http://127.0.0.1:8774/?evaluation=objectives) | [Fictional campaign](docs/research-objectives.md) showing a rejected first attempt and a separate diagnostic with four ranked questions |
| [Source selection](http://127.0.0.1:8774/?evaluation=selection) | [Retail barcode trial](docs/source-selection.md) with the model’s source choices and five local scenarios |
| [Live research](http://127.0.0.1:8774/?evaluation=research) | [Grind ten-pack trial](docs/autonomous-research.md) showing how a conflicting buy link changed the agent’s plan |
| [Autonomous planning](http://127.0.0.1:8774/?evaluation=autonomous) | [Saved book sleeve trial](docs/autonomous-campaigns.md#what-the-trial-tested) and four offline comparisons with the coordinator |
| [Campaign review](http://127.0.0.1:8774/?evaluation=orchestration) | [Blind decision trial](docs/campaign-orchestration.md#blind-decision-trial) comparing independent tool choice with the guided workflow |
| [Project runs](http://127.0.0.1:8774/?evaluation=project) | Recent runs, checks and reviewer decisions for the selected project |
| [First study](http://127.0.0.1:8774/?evaluation=terra) | [Eight saved investigations](docs/terra-evaluation.md), including a retest where an apparent gain disappears after matching the evidence |
| [Terra challenges](http://127.0.0.1:8774/?evaluation=challenge) | [Five synthetic cases](docs/observability.md#challenge-run-01) testing conflicting sources, missing coverage and shopper harm |
| [Storefront simulation](http://127.0.0.1:8774/?evaluation=storefront) | [Local two-blend experiment](docs/storefront-simulation.md) with 72 browser-checked combinations of links, saved preferences and product data |
| [Landing experiment](http://127.0.0.1:8774/?evaluation=landing) | [Controlled Grind landing checks](docs/controlled-experiments.md), saved observations and operator workflow |
| [Hypothesis design](http://127.0.0.1:8774/?evaluation=hypotheses) | [Grind experiment priorities](docs/hypothesis-prioritisation.md) and a review of three model-generated proposals |
| [Reconciliation](http://127.0.0.1:8774/?evaluation=reconciliation) | [Cross-source evidence](docs/cross-source-reconciliation.md) comparing seller offers and manufacturer guidance |
| [Lesson test](http://127.0.0.1:8774/?evaluation=feedback) | [Eight paired cases](docs/lesson-test.md) comparing answers with and without an approved reminder |

In the lesson test, both conditions got all eight decisions right. Three explanations met an additional criterion with reminders. This small synthetic study leaves open whether reminders reliably improve future decisions.

## Local operation and data handling

The [Python application](gtm_lab/server.py) serves a React frontend and stores project data in SQLite. Run `make build` after frontend edits and restart the server after Python, bundled skill or knowledge changes.

- **Demo** — `make demo` cannot use the owner’s connection. To try live analysis, open **Choose model** in chat. Select **OpenRouter → Connect OpenRouter** to approve access in a separate window. You can also enter your own OpenAI or OpenRouter key locally. A manually entered key stays in page memory and goes to the loopback server with each live turn. Disconnect or reload to return to Offline. [Connection lifetime and billing](docs/hosted-workspaces.md#connect-a-model). Never enter a key in chat.
- **Personal** — `make run` serves the [personal workspace](http://127.0.0.1:8773/) on port 8773. With an owner-only, Git-ignored `.env.local` containing `OPENAI_API_KEY`, live chat can be selected by default and use the owner’s credits. The database is `.local/workspace.sqlite` or the existing `.local/grind.sqlite` on older installations.
- **Privacy** — Keep both servers private. Anyone with access to a running instance can read stored chats and use enabled connections. Close the personal server before handing over the machine. Keep client data, keys, raw captures and provider exports out of Git.

[Live analysis](gtm_lab/adapters/models.py) uses GPT-6.1 Terra via OpenAI or OpenRouter. In ordinary chat the provider receives the question, up to four matching prior turns, campaign context including reference documents and any selected brand policy, the selected shopper, instructions, relevant skills, approved reminders and tool results. Those results can include the selected profile, product facts and research leads. The research objective planner sends the question, selected brief fields and shopper, tool guidance, remaining plan and summaries of evidence gaps. Combined research sends the turn text, ready questions, shopper label, tool guidance, plan and compact findings. Autonomous planning sends the question, selected brief and shopper, tool guidance, requested evidence summaries and remaining plan without prior chat turns. Live product research sends the question, fixed shopper goal and SKU, tool guidance, plan and extracted public facts. Source selection sends the question, UK shopper goal, reviewed barcode, eligible public listing URLs and review status, tool guidance, plan and extracted facts. Use only material approved for that provider. Each turn allows five requests and four tool calls, including explicit skill loads. There is no monetary cap. Set a provider-side budget.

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

Reusing an identical operation in the same database returns the saved outcome. Investigate interrupted calls before authorising another operation. Both adapters have mock transport tests. The OpenAI chat path has also been exercised live.

</details>

### Retail discovery and verification

The Candidates workspace uses saved offers. Operators can separately run `evaluations.retail`, `evaluations.retail.verification` and `evaluations.retail.source_discovery` with `.venv/bin/python -m`. Use `--help` for the inputs to each stage. Live runs require explicit paid access and a new output path.

Replay the recorded evidence offline with `.venv/bin/python -m evaluations.source_discovery`. The other report modules are `evaluations.cross_retail` and `evaluations.verification`. Each prints JSON to standard output. New searches can return different pages and prices. Keep the saved inputs while the verification and reconciliation workflows depend on them.

## Design history and attribution

The [original study design](docs/design-background.md) and [implementation plan](docs/implementation-plan.md) document the AI Visibility pilot. The [architecture map](docs/architecture.md) describes the current code.

The interview interface references [DEPT UK](https://www.dept.global/en-uki/) and uses its [logo](https://www.dept.global/wp-content/uploads/2025/10/logo-dept.svg). The mark belongs to DEPT®. Inter is served locally via Fontsource. Review the brand assets, research and saved examples before public release.

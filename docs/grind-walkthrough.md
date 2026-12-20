# Explore the Grind UK pilot

Start [the local demo](../README.md#run-the-demo) on port 8774. These shortcuts open the local app. Other brands start from their own [project brief](onboarding.md). Some Grind tools require specific evidence in the active project.

## Follow one recommendation

1. **Shortlist** — Compare the first three organic results for two versions of the same UK shopper question. Switch to **Evening coffee** to see why home composting alone cannot explain the result. Four recorded answers from 17 December 2026 cannot establish a visibility rate.
2. **Buying link** — Follow the recommendation to its saved destination. Compare the shared page with the Decaf variant in HTML recorded the next day. What the shopper actually saw remains an open question. Product links open today’s external pages.
3. **Decision** — Try a hypothetical feed URL. Check who should act, what to test and when to stop. **Download case brief** saves the observations, selected scenario and proposed checks locally. The actual merchant export is still missing.

**Ask about this case** drafts a question for a chat limited to the recorded example. Send it to see the answer. The offline route covers shortlists, links, the test and the limits of the evidence. Follow-ups stay in the case. Choose **New project chat** to leave it.

[My project](http://127.0.0.1:8774/?lead=project) shows the current shopper, reviewed coverage and next action. Switch to Vertuo to explore a wrong-machine control. The guided observations never fill planned slots. Other projects open directly on their own evidence. Expand **Analysis tools** for individual modules.

To repeat the desktop and mobile walkthrough against a temporary database, run `node --test frontend/lead.test.mjs` after building the app, with Playwright Chromium installed.

For a second example, choose **Explore shopper occasions · Recorded study** and send the question. Compare the morning and evening results across platforms. The [occasion study guide](mvp-demo.md#reading-the-occasion-study) explains what each count includes.

### How the guided decision is checked

For a feed or publication question, the live analyst reads the recorded test plan and returns a structured decision alongside its explanation. The app checks the next action against the selected URL scenario, the six-pair count and the prohibition on publication. It also checks five hypothetical outcomes against the [staging evaluator](../gtm_lab/plugins/ai_visibility/decisions.py).

| Hypothetical result | Required decision |
| --- | --- |
| Proposed Decaf link selects the wrong blend | Stop |
| Regular House control fails | Stop |
| Only the shared link misses once and all other checks pass | Human review only |
| A result is missing and no failure is known | Inconclusive |
| All links and controls pass | Hold the edit |

The browser streams the explanation and displays the agreed action after validation. A missing test plan, a wrong field or a detected conflicting instruction prompts review. The wording checks catch some conflicts and cannot certify arbitrary prose. A malformed reply that still fails after a retry leaves an incomplete turn. No result approves a live edit or counts as a storefront observation.

Run `.venv/bin/python -m evaluations.guided_replay` to replay the [four historical answers](../evaluations/guided_answers.json) offline. Two local responses come from saved model text. The two Render responses use the displayed text, excluding the app’s own guidance. The [replay script](../evaluations/guided_replay.py) extracts explicit claims for this small unknown-feed example. All four turns consulted the test plan. New decisions use typed fields directly. The replay leaves saved reviews unchanged.

## Choose an evidence set

Open [Shopper platforms](http://127.0.0.1:8774/?platforms=1) from the scan, project brief or sidebar. The guide shows four historical ChatGPT Search answers. The bundled project plans 12 ChatGPT Search and 12 Google AI Mode answers. The counts for other observations appear separately.

1. **Choose platforms** — To change the mix, choose **Plan with Meta Muse** or **Choose platforms for a new project**, then **Review scope**. Select one or more platforms, check the first shopper question and approve the plan. The original campaign stays intact.
2. **Collect** — Approval prepares questions locally. Open **Planned questions** or **Exploratory questions** for the chosen platform. For manual collection, run the exact question in an authorised session and paste the redacted first response and links. In the local UK decaf study, Google tasks also accept a matching UK English SerpApi export or an explicit live request using your own key.
3. **Review** — Check the matches and save a finding. Only reviewed planned consumer answers advance baseline coverage. **Ask about [platform]** summarises the selected source across the project’s shoppers. The chat model setting controls analysis. Changing it never collects shopper responses.

The header follows the displayed case, project or collection task. **Resume a chat** reopens an earlier conversation with its own evidence scope. Refresh restores the queue selection, case step and hypothetical feed choice. Keep unsaved edits separately. See [collection methods and limits](response-collection.md).

The proposed pilot includes [ChatGPT](../data/pilots/grind-chatgpt-v1.json) and [Muse](../data/pilots/grind-muse-v1.json) queues for import as separate projects. These are empty study plans. The original [24-slot design](../data/plan.csv) stays separate from the four guided examples and the two 48-answer studies. See the [collection protocol](visibility-platforms.md) for consent and platform-specific requirements.

Open **Platforms & sources** in a project with questions planned on at least two consumer platforms. Expand a shopper question to check the wording. Expand a platform row to inspect the product names, seller links and review flags. **Compare in chat** prepares an evidence question for the current project. The agent can use this tool offline.

Only complete sets with the same shopper, wording and repeat number enter the comparison. The summary counts recorded top-three appearances, explicit picks and verified offers among suitable shoppers. The controls have their own filter. [Evidence rules and pilot evaluation](cross-platform-recommendations.md)

In **Platforms & sources**, open **Plan a replication**. Check the two questions, choose an even number of rounds and set one sign-in condition. Creating the study opens a separate project with an ordered queue. Use **Ask about confidence** to interpret the paired results. The default four rounds for the three-platform Grind pilot require 48 fresh answers, including the machine controls. [Replication protocol and confidence estimates](cross-platform-replication.md)

## Trace the result to a proposed change

| What to check | Where to look |
| --- | --- |
| Does the answer point to the right item? | [Review newly cited variants](catalogue-reassessment.md) and compare product cards with the original recommendations. **Experiment selection** ranks [variant links to test](hypothesis-validation.md). Public visits require separate approval. |
| Why might the wrong blend appear? | [Diagnose the storefront locally](storefront-diagnosis.md). Compare the initial page with the selection after startup. [Test a local repair](blend-repair.md) with Dark Decaf selected and House Decaf saved. Review the regression checks across all 21 ten-pack blends. |
| How many journeys might improve? | [Replay the frozen study](commercial-impact.md) with different saved preferences. Check the exclusions. A corrected destination cannot establish incremental sales. |
| Why did the competitor appear first? | [Compare Torrié and Grind](variant-citations.md), then [test certification placement and purchase clarity](product-content-experiments.md). Use ranking explanations as hypotheses to test. |
| Is the change ready to stage? | [Intervention impact](http://127.0.0.1:8774/?impact=1) compares [15 proposed changes](intervention-impact.md) once claims are verified. Archived mentions alone leave this comparison and the [campaign decision](http://127.0.0.1:8774/?decision=1) unavailable. Check the [handoff, rollback and retest rules](campaign-decisions.md). |

## Investigate a new question

[Open the UK discovery brief](http://127.0.0.1:8774/?plan=grind) or start a new chat in the bundled project and ask **“How can we improve AI visibility for Grind?”** Guided setup works offline. Supply the market, product, audience and buying behaviour, then choose which experiences to study. Review the digital coverage map and hypotheses before approving the project.

Open **Brief → Discuss the plan** and send the suggested question. The agent identifies what to verify first. The source map lists research tasks. Approval saves the campaign and any initial review slots without contacting a platform or publishing an edit.

- In **Brief**, use **Prioritise research questions** to [rank open questions](research-objectives.md). **Prepare combined run** [shares four checks](multi-objective-research.md) across ready questions. It defaults to saved evidence. Allowing public pages permits website visits when you send, including with the local planner.
- **Return to saved research** [rechecks what changed](multi-objective-research.md#resume-a-saved-investigation). Resumption uses saved evidence only.
- **Plan and run campaign checks** [chooses one check at a time](autonomous-campaigns.md) for the current turn. **Review campaign in chat** runs the [end-to-end review](campaign-orchestration.md) to identify the stopping point and next owner.

### Retail and product checks

Open [Digital coverage](http://127.0.0.1:8774/?discovery=1) in the bundled project or use **Explore digital coverage** from a new UK Grind decaf campaign. Review the dated evidence, run **Check public pages**, then ask where the pods are sold and discussed. Public checks use a bounded list of websites. **Find & add sources** supports manual search, results files and an optional single SerpApi query with your own key.

Choose **Select research sources** in Digital coverage or Brief to check the House Decaf ten-pack barcode across retailers. Review the draft before sending. Even the local planner can request up to four public pages across Waitrose, Peeko, Ocado and All Decaf. [Review the saved evaluation](http://127.0.0.1:8774/?evaluation=selection) without external traffic.

[How discovery works](digital-coverage.md) · [First UK scan](../data/pilots/grind-uk-coverage-v1.json)

Open [Product matching](http://127.0.0.1:8774/?products=1) from **Digital coverage → Compare products**. Compare Waitrose with Ocado, then choose Peeko as the second seller. Try the two Grind letterbox variants to isolate a blend change or compare House decaf across the letterbox and bulk boxes. Read the [identity rules and evidence](product-identity.md).

Open [AI responses](http://127.0.0.1:8774/?responses=1). Choose a planned question or try a generated shopper scenario. Check the first answer against the reviewed catalogue, distinguish paid cards and citations from organic recommendations, then ask **“Inspect reviewed AI responses”**. The [collection guide](response-collection.md) covers personal assistant consent, Google imports, optional live SerpApi searches and what counts towards the baseline.

From **Records → Linked offers**, check newly cited pages, review the variant evidence and compare [original and current matches](response-collection.md#follow-an-answer-into-digital-coverage). Catalogue updates leave the observation and its rank intact.

Open [Competitors](http://127.0.0.1:8774/?competitors=1) for a UK Grind decaf project. Compare Torrié with Grind House Decaf, open a shopper row to see the reviewed answer, and inspect the evidence behind each proposed test. Ask **“Why did ChatGPT prefer Torrié?”** or **“What hypotheses can we test?”**. [Evidence and test design](competitor-intelligence.md)

Open [the ranked hypotheses](http://127.0.0.1:8774/?competitors=hypotheses) to see the reviewed answer, rival explanation, measurement and decision rule for each test. Ask **“Which hypothesis should we test first?”** The [method and model evaluation](hypothesis-prioritisation.md) explain why the Grind demo starts with blend selection.

Open [Merchant readiness](http://127.0.0.1:8774/?merchant=1) to compare the UK Grind House Decaf and Torrié ten-packs. Inspect the product markup and HTML purchase targets, refresh the three public pages or compare authorised CSV and TSV exports. Ask **“Compare Grind and Torrié merchant readiness.”** The [guide](merchant-readiness.md) includes a synthetic example and evidence limits.

For a fresh check of the UK ten-pack, open [Merchant readiness](http://127.0.0.1:8774/?merchant=1) and choose **Research live product links**. Sending the draft starts [one research run](autonomous-research.md) with up to four public Grind page requests, even with the local planner. [Inspect the saved trial](http://127.0.0.1:8774/?evaluation=research) without contacting Grind or a model.

### Catalogue and retrieval experiments

| Open in the local app | Question | Study |
| --- | --- | --- |
| [Commerce protocols](http://127.0.0.1:8774/?protocols=1) | What can a shopper retrieve from Grind’s UCP catalogue? | [UK and default searches, blend selection and exact lookup](commerce-protocols.md) |
| [Discoverability](http://127.0.0.1:8774/?experiment=1) | Did asking for compostability change which pods appeared? | [Four catalogue searches compared with ChatGPT](catalogue-discoverability.md) |
| [Shopper intent](http://127.0.0.1:8774/?intent=1) | Which requirements disappear when a question is rewritten? | [Six query pairs](shopper-intent.md) |
| [Retrieval simulation](http://127.0.0.1:8774/?simulation=1) | Which rules reproduce two observed shortlists? | [Six candidate strategies](retrieval-simulation.md). Scoring needs both reviewed answers. |
| [Validation](http://127.0.0.1:8774/?validation=1) | Did the frozen rule predict new recommendations? | [Four new answers](simulation-validation.md). The rule matched 4 of 12 ranks. Seven positions featured products outside the panel. |
| [Candidates](http://127.0.0.1:8774/?candidates=1) | Which competitors belong on the monitoring list? | [Original and expanded catalogues](candidate-discovery.md) |

Run `.venv/bin/python -m evaluations.candidate_agent` for three isolated offline checks. The default suite makes no paid calls.

### Retail discovery and verification

The Candidates workspace uses saved offers. Operators can separately run `evaluations.retail`, `evaluations.retail.verification` and `evaluations.retail.source_discovery` with `.venv/bin/python -m`. Use `--help` for the inputs to each stage. Live runs require explicit paid access and a new output path.

Replay the recorded evidence offline with `.venv/bin/python -m evaluations.source_discovery`. The other report modules are `evaluations.cross_retail` and `evaluations.verification`. Each prints JSON to standard output. New searches can return different pages and prices. Keep the saved inputs while the verification and reconciliation workflows depend on them.

## Try the original Ocado wording test

Switch back to the original **Grind · UK decaf pods** example for this separate [worked case](../data/examples/grind.json).

**Should Grind ask Ocado to clarify which machines its decaf pods fit?** The example compares “Nespresso compatible” with a proposed edit, “Fits Nespresso Original machines. Does not fit Vertuo.”

Ask these questions in order in the same chat. Open the tool results to compare the short summary with the full listing and manufacturer guidance.

| Ask | Expected result using only the summary |
| --- | --- |
| Would clearer wording help an Original owner choose Grind? Test the proposed copy. | Unclear → Fits |
| What about a Vertuo owner? | Unclear → No fit |
| What about an unknown machine? | Ask → Ask |

With the full listing and brand guide, both versions lead to the same decision for each shopper. The test uses supplied annotations. Verify the exact retail pack and current price before proposing a change.

Now ask **“How often do ChatGPT and Google recommend Grind?”** The original project starts with **0 of 24 planned answers reviewed**. Recommendation frequency is still unknown. The [capture plan](../data/plan.csv) covers four shopper situations, two surfaces and three repeats. Only a human-reviewed consumer answer in **Evidence → Capture queue** counts. Each reviewed slot locks on save. Simulations, imported provider records and agent evaluations stay separate.

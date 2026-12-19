# From shopper question to reviewed recommendation

[Open AI responses in the local demo](http://127.0.0.1:8774/?responses=1) · [Platform protocol](visibility-platforms.md) · [Product identity](product-identity.md)

## Choose the source before collecting

Start at [AI platforms](http://127.0.0.1:8774/?platforms=1). The bundled plan stays fixed. Use **Plan with** to preselect a source for another brief, or choose multiple platforms in **Review scope**. Approval generates tasks locally. The platform list uses the project’s saved observations. The guide’s four recorded answers never populate an empty project.

| Platform | How an answer arrives | How it counts |
| --- | --- | --- |
| ChatGPT Search | Operator pastes the first search answer | Planned after review, otherwise exploratory or validation |
| Meta Muse | Operator pastes the redacted first answer and records session conditions | Planned after review or exploratory |
| Google AI Mode | Manual capture, JSON import or one explicit SerpApi request | A reviewed planned manual answer can count. Provider results stay separate |
| Google AI Overviews | Manual panel capture, JSON import or up to two explicit SerpApi requests | Separate search study |
| ChatGPT Dots | Disclosed private case after permission and acknowledgement | Outside the baseline and agent product summaries |

The platform chat summarises saved product matches for one platform across shoppers. It reports counts for provider and validation samples separately. The chat cannot run a shopper search. The **Records** tab and its export cover the full project.

## Run one observation

1. Select **Planned** to fill an approved slot. The bundled project has 24 slots across ChatGPT Search and Google AI Mode. **Generated** opens a separate set of eight exploratory tasks. **Validation** holds the [four frozen ChatGPT questions](simulation-validation.md) separately. Follow their listed order, capture one first answer per fresh signed-out conversation and record consecutive organic ranks from one. For Muse, Dots and Overviews, [approve a UK discovery campaign](http://127.0.0.1:8774/?plan=grind) with those experiences selected.
2. Copy the exact question. Follow the platform instructions in the task. Use an authorised session and log the actual settings, location, visible search activity and any carryover. For Dots, obtain permission, disclose the research and wait for acknowledgement first. Keep personal material out of the demonstration.
3. Paste the redacted first response, including product cards and ads on their own lines. Paste visible public HTTPS links one per line. Use **No answer** for an inaccessible surface, an incomplete answer or a missing Overview. This leaves the question open.
4. Select **Check catalogue matches**. Review each suggested excerpt against the original. Add missed products, split combined results into exact excerpts, remove irrelevant lines and associate only the destination shown for that specific product. Classify competing products too. Record organic position only when the order is observable. A first pick requires an explicit choice.
5. Recheck edits and assign the answer-level finding. Confirm the observation time, actual session and supporting evidence. Save once. **Records** preserves the prompt, first answer, catalogue revision, link evidence and reviewed matches. The export includes all project observations, including private cases. Keep it private and redact it before any wider use.

## How the agent helps

Ask **Generate realistic shopper queries**. The [question generator](../gtm_lab/plugins/ai_visibility/collection.py) uses reproducible UK Grind decaf pod templates. It varies Original, Original plus a home composting preference, unspecified machine and Vertuo. The bundled brief adds a ten-pack, a ceiling below £6 before delivery and no subscription. The target brand and sellers are withheld. Overviews use terse search terms. Dots gets one disclosed fictional task. These are experimental controls. They do not estimate how often real shoppers use each wording, recreate private histories or establish how an assistant ranks products.

Ask **Inspect reviewed AI responses**. The analyst sees summaries of reviewed excerpts, with planned and non-personal exploratory observations labelled separately. It cannot dispatch searches or save observations. The report omits raw answer text, personal cases and provider excerpts. Earlier reviews remain readable without inferred rank. Only approved consumer slots count towards baseline coverage.

## Resolve a product before judging suitability

| Observation | How to interpret it |
| --- | --- |
| Grind without identifying details | Brand or product family only |
| House decaf, ten pods and a retailer name | A candidate that still needs a specific destination or reviewed barcode |
| Waitrose product link with compatible Grind attributes | A reviewed offer. Check machine, order option, pack, price and any subscription conditions |
| Ocado destination with an unresolved blend | A listing only. The shared count cannot establish the same variant as Waitrose |
| A reviewed GTIN shared by Waitrose and Peeko | One trade item. The two order options still require separate checks |
| Contradictory blend, count, seller or barcode | Resolve the conflict before claiming a match |

A verified endorsement requires a compatible profile, an organic top-three recommendation, a matching offer URL and a qualifying reviewed offer. The operator checks current conditions and intent. A listing can be cited, mentioned, ruled out or sponsored without being an organic recommendation. The matcher has no independent way to authenticate a pasted answer or confirm that a shopper could check out.

## Follow an answer into Digital coverage

1. Open [Records](http://127.0.0.1:8774/?responses=records) and select **Linked offers**. [Digital coverage](http://127.0.0.1:8774/?discovery=1) groups the destinations attached to reviewed Grind excerpts. Tracking parameters are removed. Each use keeps its answer ID, observation time, role, original match and catalogue revision. Unassigned sources, private Dots sessions and provider imports stay out.
2. Choose **Check product page** to inspect just that destination. The UK connector accepts specific public page paths. Other URLs can be added for manual review. Nothing is fetched when reading an answer or asking the analyst a question.
3. Inspect prices, stock wording and variants against the page. The Grind proposal requires matching product group and variant URLs, distinct merchant IDs and selectors, consistent pack counts and prices, and in-stock offers. Review conflicting or missing information in the source register. A page check alone cannot add an offer.
4. **Approve variants and rematch** saves a new catalogue revision. Open **View answer** to compare the original and current product identity. The response export keeps original observations and the current interpretation in separate fields. Later catalogue corrections can weaken a match too. Ask the agent **Re-evaluate catalogue matches for these responses**.
5. A shared product page can contain both a recommended blend and another blend mentioned as an alternative. The link may open on a different default. SKU and variant URL identify the merchant offer. Only reviewed GTIN evidence can establish equivalence across retailers.

The [reconciliation code](../gtm_lab/plugins/ai_visibility/feedback.py) computes current matches from the active catalogue on each read. Discovery revisions are stored separately from immutable responses. A better match never supplies an extra observation or retroactively qualifies an endorsement.

## Google provider path

Select **SerpApi** on a Google task. Supply a successful UK English export for the exact query and engine or explicitly run a London desktop query with your own key. [AI Mode](https://serpapi.com/google-ai-mode-api) uses one request. [Google Search](https://serpapi.com/ai-overview) can return an inline Overview or require one immediate [panel retrieval](https://serpapi.com/google-ai-overview-api). Check quota before starting. A token-only file cannot trigger a network request.

The [adapter](../gtm_lab/adapters/google_answers.py) keeps search identifiers, provider time, location, representation, text and source links. It discards the original payload. Reconstructed Markdown, partial snippets, ordinary results and missing panels stay unscored. Review provider output against the rendered experience before relying on it. Failed retrievals do not create answers. Log the attempt separately. The older CLI import remains a separate AI Mode file reader.

## Limits and validation

The module uses a single locked review per question ID. Use [Plan a replication](cross-platform-replication.md) for a separate paired study. Each planned review in that project also needs the actual sign-in state and confirmation of whether the conversation was fresh and settings matched. There is no automatic collection from signed-in consumer accounts. No synthetic answer is shipped as field evidence. Run `make check` to exercise routing, selection, seller and barcode conflicts, permissions, storage isolation and the mocked two-request Overview path.

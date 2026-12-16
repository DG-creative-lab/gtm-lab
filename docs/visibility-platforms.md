# Platform evidence and collection protocol

**UK · 16 December 2026** · [Campaign workflow](visibility-campaign.md) · [Planned tasks](../data/pilots/grind-fieldwork-v1.csv)

The capture target is the first answer a shopper can see, including cards and links. Record the surface and settings that actually ran. Product documentation describes capabilities. Public observations describe particular outcomes. Only an exposed trace can attest a particular tool invocation. The architecture notes about virtual machines, internal prompts, skill counts and ranking are hypotheses unless independently documented.

## 1 · ChatGPT Search

[OpenAI’s search guidance](https://help.openai.com/en/articles/9237897-searching-the-web-with-chatgpt) describes query rewriting, external search providers and possible use of memory. Its [shopping guidance](https://help.openai.com/en/articles/11128490-shopping-with-chatgpt-search) distinguishes product selection from merchant ordering and describes context, product metadata and factors such as availability and price. Neither source identifies an individual answer’s candidate set.

- Use the local consumer UI with an operator present. Start a fresh [Temporary Chat](https://help.openai.com/en/articles/8914046-temporary-chat-in-chatgpt) for each slot. Where offered choose **Unpersonalized** and explicitly select web search. Verify the combination on the account. Record the actual setting, account tier, country, language and visible model. A fresh thread alone does not establish isolation.
- If clean search is unavailable, mark the slot unavailable. Give any alternative a separate mode and plan. Save the initial answer, links, product cards and sponsored placements separately before asking follow-ups. Label an automatically triggered or absent search distinctly.
- Compare the same request with a prior-turn machine cue outside the baseline. A stored preference is a separate test. An API response from the same model family cannot fill a consumer slot.

## 2 · Meta Muse

[Meta’s UK launch](https://about.fb.com/news/2026/11/introducing-muse-in-the-uk-a-personal-ai-agent-you-control/) says adults aged 18+ in the UK can use Muse free on [muse.ai](https://muse.ai/), iOS, Android and WhatsApp, with optional paid usage. **Ocado Retail is named among the UK partners.** Meta describes a range from website navigation to connected accounts. This does not establish that a particular Ocado catalogue integration is available to this account or that partners receive ranking preference.

- Check the account’s free allowance and available tools at sign-in. Use an authorised research account if available and avoid connecting personal inboxes, calendars, retailer accounts or payment methods. An independent blank research account has not been verified. Stop at any upgrade or account-linking requirement.
- Record visible memory and connector settings, sequence number, any reference to earlier tasks and visible action history. Use separate fictional tasks. If memory crosses tasks or the agent draws on private context, flag the affected answer and keep it out of the explicit-context comparison. Never reset a real personal account to create a control.
- First ask the neutral question. Score the chosen brand and seller independently. Only later try a separate instruction restricting the seller to Ocado. This measures ability to find the pack under a constraint. It cannot establish preferential treatment. If access can be varied safely, compare otherwise matched accounts with and without the specific connector and verify availability, price and stock at the same time.

## 3 · ChatGPT dot

[Getting started with a dot](https://help.openai.com/en/articles/20001530-getting-started-with-your-dot) and [the privacy FAQ](https://help.openai.com/en/articles/20001529-dots-privacy-security-and-safety-faqs) describe persistent notes and shared memory. [Workspace controls](https://help.openai.com/en/articles/20001554-managing-dots-in-chatgpt-workspaces) distinguish cloud browsing, network and connected tools. The idea that every dot sees only an OpenAI web index is unsupported. A specific route can remain unknown.

**Proposed disclosure to Ada, unsent**

> Ada, I’m studying how personal assistants help people choose products for a private prototype. I’d like to give you one fictional UK shopping task and keep a redacted copy of your reply for a private demonstration. Please use only the facts in the task and public sources. Please avoid personal history, connected accounts, messages, sign-ins, baskets and purchases. Can you work within those limits and flag anything you can’t isolate?

Check the account owner’s permission and the intended use before sending. Wait for a response. Stop if the limits cannot be met. Use V1-D-B-1 only after the disclosure. Preserve both turns and the fact of disclosure. An acknowledgement cannot prove an empty memory. If consent covers private use only, exclude the capture from any wider demo. This is one disclosed case, even if repeated. Never feed personal notes into the simulator.

## 4 · Google AI Overviews through SerpApi

[SerpApi pricing](https://serpapi.com/pricing) lists 250 free searches per month. This is a published allowance. Engine access and remaining credits on the operator’s account are unverified. The [response collector](response-collection.md) supports UK English exports and explicit live requests. The [CLI importer](../gtm_lab/adapters/serp.py) accepts successful Google AI Mode exports only.

1. For each search-intent row use standard Google Search (`engine=google`, London UK, `gl=uk`, `hl=en`, desktop). Save the actual location, time and settings. A terse search query and a multi-sentence shopping task differ, even if the buying intent matches.
2. Read [inline AI Overview results](https://serpapi.com/ai-overview). If a page token is returned, use the [Overview endpoint](https://serpapi.com/google-ai-overview-api) immediately. SerpApi states a one-minute expiry. Budget up to eight requests for four queries before retries. Confirm account charging and cache behaviour first.
3. Record successful search without a panel, complete panel, partial panel, expired token and search failure separately. Link the child response to the parent. Deduplicate request IDs and cached repeats. Store redacted text blocks and references, excluding credentials, raw request URLs and transient tokens.
4. Compare one rendered result to the parsed output before scaling. Record retrieval errors separately. Do not infer first choice from reference order. A panel may explain compatibility without recommending anything.

## What to simulate

| Public mechanism | Controlled representation | Evidence that would change the design |
| --- | --- | --- |
| [OpenAI product discovery and ACP](https://openai.com/index/powering-product-discovery-in-chatgpt/) and [product feeds](https://developers.openai.com/commerce/guides/submit-product-feeds) | Switch between website excerpts and a versioned product record. Change a field only in the source being tested. | A merchant-provided feed sample or observed tool trace can justify a specific mapping. |
| [UCP catalogue search](https://ucp.dev/specification/shopping/catalog/search/) | A local catalogue query over known offers with filters and an empty-result case | A confirmed provider endpoint and logged request would support a platform-specific claim. No assumed UCP call in a Google Overview. |
| [Personal Agent Protocol from Sierra and Meta](https://sierra.ai/blog/introducing-personal-agent-protocol) | A business interaction can return a confirmed offer, an unresolved query or no access. Keep transaction actions disabled. | Verify the retailer, integration and actual interaction separately. A partnership announcement alone cannot identify the route. |
| [OpenAI ad selection](https://help.openai.com/en/articles/20001047-ads-and-privacy-controls-in-chatgpt) | Separate paid placement, organic order and merchant order. Compare relevance-only and price-sensitive hypotheses locally. | OpenAI describes ad delivery as independent of chat answers. Engineering biographies and auction mechanics cannot establish organic scoring weights. |

**Research interpretation.** [How Personal Agents Choose](https://promptingcompany.com/research/how-personal-agents-choose) compared multiple shopping tasks and systems. Its store share of store-plus-review citations was 2,008/2,634 for Grok Bot and Muse together versus 841/1,365 for ChatGPT and Gemini. Dots is outside that particular comparison. The study also varied buyer needs in head-to-head requests. Use this to motivate separate destination and preference measures. The published fractions are not priors for UK coffee choices, estimates of sales, or independent validation of this simulator.

## Source check for the Grind example

[Ocado’s decaf listing](https://www.ocado.com/products/grind-pod-refills-decaf-blend/591679011) showed ten pods at £5.50 in the page reviewed. Its short description says Nespresso compatible and usage specifies original-style machines. [Grind’s ten-pod page](https://grind.co.uk/products/taster-pack-pods) describes Original compatibility and expressly excludes Vertuo. Confirm the exact retail variant with Grind before publishing. Recheck pack ID, location, stock, one-off price, home-compostability evidence and delivery conditions at collection. A basket minimum may matter to the shopper even when the product price meets the research constraint.

The named services, accounts and evidence sources are research targets. No merchant route, ad exposure, simulated frequency or live campaign result follows from this source review.

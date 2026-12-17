# Shopper intent and query transformation

Open [Shopper intent](http://127.0.0.1:8774/?intent=1) in the UK Grind demo. Pick a row, switch between the original and home-composting questions and inspect the terms retained, information omitted and remaining offer checks. **Discuss shopper intent** reads the current project evidence.

## What the shopper asked

The two source questions come from the [paired experiment](catalogue-discoverability.md). They ask for UK decaf pods for a Nespresso Original machine, ten to try after dinner for under £6 before delivery, without a subscription. Only the second states a home composting preference. Treat that preference as negotiable until clarified. A keyword search can carry the topic while losing how strongly the shopper feels about it.

The design draws on [The Geometry of Intention](https://ai-knowledge-hub.org/library/geometry-of-intention-llms-human-goals-marketing/). The article treats a proposed goal as revisable. Its [cited dialogue study](https://aclanthology.org/2024.acl-long.90/) examines a different task. Neither establishes how a shopping assistant rewrites a question. We adopted three practical safeguards.

1. **Record what was said.** Each stated detail links to a phrase in one controlled question. GB remains in the country field. The two questions contain no personal history, decision role or deadline.
2. **Keep alternatives open.** The request for picks and sources suggests comparing options. A trial purchase also makes checking product fit plausible. A reviewer can choose either or mark the task unclear. This changes the candidate starting search or prompts clarification. The original reading stays visible. Only the latest assessment per question is stored in the project, keyed to a digest of the exact wording. A reviewer’s choice is a judgement, not shopper confirmation.
3. **Measure retrieval independently.** The template rules and paired searches are set before retrieval. They use neither ChatGPT answers nor product rankings to choose a task. An unclear reading withholds a recommendation. The controlled search grid stays constant for every reading. Arbitrary shopper messages are outside this pilot.

## Results on 17 December 2026

Each row gives the 10 Pod Box position on the first page of [Grind UCP](https://grind.co.uk/.well-known/ucp). For short searches, the second column of results adds the prefix “home compostable”. The full question adds the preference sentence. The [saved run](../data/examples/grind-intent.json) includes exact strings, UTC times, ordered product IDs and response digests.

| Original wording | Original position | With composting | Change in position |
| --- | ---: | ---: | --- |
| Full shopper question | 6 | 8 | Down 2 |
| decaf coffee pods | 9 | 4 | Up 5 |
| decaf pods | 5 | 4 | Up 1 |
| Nespresso compatible decaf 10 pods | 7 | 5 | Up 2 |
| decaf coffee capsules | 9 | 4 | Up 5 |
| coffee capsules | 1 | 1 | Same |

Replacing pods with capsules left the group position unchanged in both conditions. Removing decaf from the capsule queries placed the group first but lost an explicit constraint. “Nespresso compatible” also loses the Original machine line. The full and shortened questions differ in multiple ways, so the reversal alone cannot identify the responsible term.

All 12 results included the House Decaf variant, PODTRIAL-D, in stock at £4.75. Its description mentioned Original compatibility and home composting. Those are merchant claims. No search response supplied a URL for the specific variant or confirmed one-off purchase terms. Verify those separately before linking. Group position, variant presence, selection at the destination and recommendation by a platform are different measurements.

## Reproduce and challenge

Export the current JSON before choosing **Repeat 12 searches**. The host checks the profile and advertised tool, then runs one sequential pass using the same GB context and [example profile](https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json). Pairs alternate which condition goes first. Only a complete valid run replaces the prior project result. The analyst cannot send arbitrary queries or reviews to the merchant. No baskets or purchases are created.

This is a descriptive pilot with one observation per string. Repeat in independent time windows with reversed pair order and reserve unseen paraphrases. Track retrieval of the exact SKU and verified purchasing destination before using position to break ties. To evaluate interpretation separately, have reviewers label new tasks before seeing outcomes, retain disagreements and count abstentions. The two questions cannot establish a general pattern, validate a shopper persona or reveal which searches ChatGPT actually performed.

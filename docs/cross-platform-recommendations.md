# Cross-platform recommendations

This is a read-only view of the active project. The Platforms & sources page and the analyst tool share the same calculation in [recommendations.py](../gtm_lab/plugins/ai_visibility/recommendations.py). No new network collection, memory updates, public changes or merchant actions follow from a comparison. A chat saves its report snapshot. The report and its copy action use the tool’s calculated summary. Live model interpretation is available separately. When its plan or reviewed comparison evidence changes, the chat labels the old report historical, hides its suggested checks and offers a current comparison. Older reports without a snapshot are treated as historical. The fingerprint also includes a comparison-algorithm version; when changing calculation rules, bump that version. While a workspace refresh is pending or has failed, comparison checks, comparison actions and copying stay unavailable in the chat and Platforms view until the refresh succeeds.

## What the numbers mean

The plan defines the platforms and required observations. The comparison includes ChatGPT Search, Meta Muse and Google AI Mode when planned. Each group must have the same case, exact question and repeat number on all of those platforms. A partial set remains visible and contributes nothing to any platform's matched totals. The original review, recommendation excerpt and rank remain evidence of what was captured. Current catalogue evidence is reconciled separately when checking whether an offer is verified; a later catalogue refresh cannot change a captured recommendation or its rank.

Only profiles marked Fits contribute to headline metrics. Controls remain available for reviewing conditional answers and incompatible recommendations. Count each suitable answer at most once per measure.

- **Top three** requires an organic recommendation with a recorded rank from 1 to 3 and an explicit brand-and-product title in the reviewed excerpt. For the UK Grind case, a short “10 Pod Box” title naming House Decaf or Dark Decaf also qualifies with its matching direct variant link. A contextual mention, byline, citation, generic brand URL or paid placement alone cannot establish that rank.
- **First pick** requires the reviewed pick flag. A conditional list can have no universal choice.
- **Verified offer** requires a verified review, a qualifying attributed brand-and-product recommendation in the top three, and a reviewed source linked to that same offer. Current reviewed listing evidence must still support the product identity and the task’s purchase terms. Legacy observations without enough attribution, source or listing evidence remain unverified; a missing attributable excerpt also leaves the recorded position unresolved. An unresolved count includes suitable answers with no known brand position unless absence was explicitly reviewed.

The operator still classifies excerpts, seller links, ranks, picks and offer suitability. The tool extracts adjacent card bylines and some UK price lines. It flags apparent brand extensions, seller-domain disagreements, unresolved listings and price differences. These are review cues. Card formats vary, and a displayed merchant may differ from the destination. Display order does not reveal a ranking algorithm.

## Agent behaviour and checks

The offline router gives explicit platform comparisons priority over the earlier composting catalogue replay. Explicit UCP requests retain that path. The agent sees up to eight sets with top-three products and explicit picks. The workspace holds the full comparison. Guidance treats captured text as evidence and keeps fictional shopper scenarios distinct from synthetic datasets.

Next checks prioritise incompatible endorsements, missing or misaligned evidence, suspicious labels, exact offers and controlled repetition. Verify the sample before acting on an apparent preference effect. A different session or order can produce a different result.

Run `make check smoke` to verify the comparison and workspace using offline fixtures.

Use [Plan a replication](cross-platform-replication.md) to freeze a separate schedule. The ordinary comparison continues to show all matched answers, including sessions excluded from replication estimates.

## Grind UK pilot replay · 18 December 2026

The local pilot contained 12 operator-reviewed answers and 33 organic recommendations. Six answers were eligible. Grind appeared three times, won one pick and had one verified offer. The Muse card labelled GRIND Basketball led to the Ocado coffee page. The exact variant remained unresolved. The two Google cards showed different prices from the linked catalogue entries.

A fresh analyst chat with no supplied picks or conflicts chose compare_recommendations. It used two model requests and one tool read, reported the six picks correctly, distinguished provenance and flagged all three discrepancies. This was one bounded test on existing evidence, with unrelated tool results restricted. It did not test autonomous collection or establish a stable market ranking.

Run `make check` for regression tests. The [comparison tests](../tests/test_recommendations.py) use invented fixtures. The local answers, account information and model transcript are excluded from version control.

# Which change should the Grind team test first?

[Open Intervention impact](http://127.0.0.1:8774/?impact=1) · [Compare storefront rules](storefront-simulation.md) · [Review the live experiment](controlled-experiments.md)

**The current archived search records do not establish affirmative compatibility or composting claims.** The live comparison is withheld until a new compatible paired search confirms them. Keep price, stock, the ten-pack and the prompts fixed. The first live browser experiment was rate limited. It supplied no evidence about which rule Grind uses.

## Read the demo

The following is an illustrative replay using synthetic affirmative claim controls, not a current verified recommendation. Its shared-link baseline produces 108 top-three cards in 1,296 synthetic cases. The HTML buy target on the shared page identifies regular House, so none of these cases meets every check. Requiring alignment is deliberately conservative. An HTML link alone cannot tell us what a basket would contain.

| Proposal | Top three | Unique match | All checks agree | New mismatches |
| --- | ---: | ---: | ---: | ---: |
| Shared link baseline | 108 | 54 | 0 | 0 |
| Name the blend | 108 | 108 | 0 | 0 |
| Supply the selector | 108 | 81 | 30 | 0 |
| Honour an explicit link without supplying one | 108 | 54 | 0 | 0 |
| Supply and honour the selector | 108 | 81 | 54 | 0 |
| Retry a category query alone | 216 | 108 | 0 | 108 |
| Supply and honour the selector, then add the retry | 216 | 162 | 108 | 54 |

The leading change leaves reach unchanged. Of the 108 cards, 54 still have a mismatch because the selector was dropped. Switch to **Selector dropped** and the alignment gain disappears. Choose **Require one-off proof** and no offers from Grind pass this stricter screen because the search records leave subscription terms unknown.

The last proposal fixes 54 existing mismatches while introducing 54 others. Comparing only net totals would hide the new failures. Each proposal is evaluated against the same baseline case by case. The safe test list excludes any new mismatch and requires an increase in aligned cases. It sorts by more aligned cases, then lower effort, then more unique matches. Ties use change IDs. These are staging priorities only.

## Design and measurement

The [model](../gtm_lab/plugins/ai_visibility/experiments/interventions.py) crosses two prompts, three catalogue depths (3, 5, 10), six ranking policies, two naming states, two citation behaviours, three blend selection rules and three saved preferences. All 1,296 combinations count equally. The stricter terms check repeats the entire design separately. The assumptions are deliberately varied, with no claim about the frequencies or independence of real shopper behaviours.

1. **Retrieval.** Start from the [paired searches](../data/examples/grind-intent.json) or the current compatible project run. The reference positions for the full and category queries are 6 and 9 for the plain request, 8 and 4 with composting. A retry consults the recorded category result once if the full request fails the screen. A full-query absence can establish exclusion when the page covers the cutoff or confirms no next page; an unobserved depth remains unknown and withholds the comparison. No merchant ranks are invented. The design assumes an owned search tool can do this. It does not establish how ChatGPT searches.
2. **Shortlist.** The existing [ranking policies](../gtm_lab/plugins/ai_visibility/retrieval.py) use the [dated panel](../data/examples/uk-retrieval-panel.json). Only Grind has a merchant search cutoff. Hold all other offers fixed. The panel was assembled retrospectively. On this panel, the composting prompt accounts for every Grind top-three case.
3. **Product match.** The [campaign matcher](../gtm_lab/plugins/ai_visibility/collection.py) receives a synthetic generic or House-specific ten-pack card and a shared or exact link. A Dark Decaf alternative makes a generic shared card ambiguous. This is a test fixture. The naming proposal assumes the assistant adopts the supplied variant name. Real answers may rewrite it.
4. **Destination.** Use only the [browser-checked matrix](../frontend/public/storefront-study.json) with the Decaf offer present and the HTML buy relation following the destination. Changing selection priority affects only an explicit variant. A shared link keeps its original behaviour. A mismatch means that a top-three card fails the visible blend or HTML destination checks. A correct destination still needs a unique product match for full alignment.

A proposal costs the sum of its relative planning points. Naming costs one, supplying the URL and a category retry cost two each, and changing selection priority costs three. These are provisional estimates. The dashboard shows the outcome with each selected change removed in turn. These differences can interact and should never be added together.

## Run a controlled follow-up

Use [Campaign decision](campaign-decisions.md) to review an eligible destination proposal, download its implementation brief and record the operator’s staging decision and paired results.

In a merchant-approved test environment, compare the [shared page](https://grind.co.uk/products/taster-pack-pods) and [Decaf selector](https://grind.co.uk/products/taster-pack-pods?variant=40922412449849) under both the current and proposed selection rules. Include fresh sessions, deliberately saved preferences and another blend. Reject a change that misroutes a previously correct visit. Confirm one-off eligibility and inspect the submitted feed first. If the exact URL was already supplied, trace where it disappeared. Require permission and verified ingestion before an external test.

Ask the agent **“Which intervention should we test first for Grind House Decaf?”** The read-only `simulate_interventions` tool uses the same comparison as the dashboard. It requires a compatible Original-machine, decaf ten-pack, under-£6 and one-off brief, plus affirmative Original compatibility and home-compostability evidence in the relevant paired results. General decaf and House Decaf briefs are supported; a brief requesting Dark Decaf is not treated as this House Decaf scenario. Older mention-only results are unconfirmed. An unconfirmed destination cannot establish a shared-link baseline. If a category fallback search is unconfirmed, only the fallback proposals are withheld; independently supported comparisons remain available. Exporting JSON records the selected proposal, assumptions, designs, counts and alternatives. Neither action changes merchant data, campaign answers or hypothesis priorities.

## Offline checks

```sh
.venv/bin/pytest -q tests/test_interventions.py tests/test_workspace.py -k intervention
make check
```

The [independent checks](../tests/test_interventions.py) enumerate the expected reference outcomes, exercise alternate purchase terms, exclude invalid inputs and confirm that newly introduced errors block prioritisation. Use `make storefront` to rebuild the browser matrix if its source changes. The simulation cannot establish causal effects on assistant ranking, shopper preference or sales.

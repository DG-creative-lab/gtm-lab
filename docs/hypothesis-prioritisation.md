# Which Grind hypothesis should we test first?

[Open the campaign priorities](http://127.0.0.1:8774/?competitors=hypotheses) · [Review the live exercise](http://127.0.0.1:8774/?evaluation=hypotheses)

The first question for the UK ecommerce lead is whether a shopper who follows a House Decaf recommendation actually sees that blend. The [shared taster pack](https://grind.co.uk/products/taster-pack-pods) and [House Decaf selector](https://grind.co.uk/products/taster-pack-pods?variant=40922412449849) both displayed House in the original session. The HTML buy links targeted different SKUs. The second visit could have inherited the first visit’s selection. No basket or sale was observed.

The [controlled landing experiment](controlled-experiments.md) now implements the first test. The saved run could not verify either blend. Project results are collected separately in Merchant readiness.

## Leading experiment

Open each URL in an isolated browser session and vary which URL is checked first within device and day. Record assigned URL, retained URL, displayed blend after loading and the HTML buy target before any interaction. Keep market, price, stock and copy fixed. Test returning sessions separately. Record failures and unclear results explicitly.

For **each** URL divide visits showing House Decaf before interaction by all assigned visits. Report failed loads alongside this rate. Consistently correct selector visits weaken the proposed selection failure. If the selector works only on fresh visits, inspect session persistence. If both URLs fail, check the storefront before proposing any feed change. If both reliably display House Decaf, move the landing test down the queue.

A feed experiment depends on evidence that a shared URL was actually submitted, reliable blend selection, merchant approval and confirmed ingestion. If an export already contains the exact link, investigate the platform citation first. For an approved change, compare the exact-destination rate per eligible assistant answer, including absences, with an unchanged comparison blend. Freeze sample size, exclusions, minimum useful effect, held-out prompts and decision rule before starting. Track unsuitable recommendations separately.

## How the queue changes

The [campaign rules](../gtm_lab/plugins/ai_visibility/hypotheses.py) run through the existing `propose_hypotheses` tool and the [hypothesis design skill](../gtm_lab/plugins/ai_visibility/skills/hypothesis-design/SKILL.md). The comparison tab, chat report and JSON export share the same proposals. Ask **“Which hypothesis should we test first, and what would change the order?”**

| Current order | Evidence required | Decision the test informs |
| --- | --- | --- |
| 1. Landing | A suitable shopper, organic named recommendation, unique current listing match, one ten-pack, shared destination, blend choice and known selector | Does the visible selection persist in fresh sessions? |
| 2. Catalogue | The matching Grind House Decaf destination above, regular House default, successful Decaf selection and lookup, shared selected product link | Does the catalogue return the exact SKU with only a generic destination? |
| 3. Visibility | A unique reviewed exploratory ChatGPT Search pair with the exact original prompts, reviewed absence and a ranked House Decaf recommendation | Does the preference contrast repeat across new sessions and unfamiliar paraphrases? |
| 4. Purchase terms | A stated one-off rationale for a Torrié first pick, a ranked Grind recommendation in the same suitable answer and a usable price comparison | Does a truthful buy-once label improve shopper understanding? |

This is an ordinal policy chosen for the UK decaf campaign. Potential wrong-blend harm and quick diagnostic checks come before repeated model sampling and a shopper study. A pair showing House Decaf on both URLs demotes the landing check below the other tests. Distinct supporting tasks break ties before URL order. Multiple mentions of one task never add votes. Confidence describes the limits of the observations. No ranking weight, conversion gain or success probability is estimated.

A new workspace needs its own reviewed answers. Dated merchant observations can help interpret a matched recommendation but cannot create one. The [retailer reconciliation study](cross-source-reconciliation.md) remains a separate research sample. Its competitors and historical stock are not transferred to a customer project. This module proposes tests only. It never updates feeds, marks an experiment complete or counts exploratory prompts toward the baseline.

## Independent model exercise

The [case](../evaluations/hypothesis_case.json), [instructions](../evaluations/hypothesis_agent.py) and [criteria](../evaluations/hypothesis_protocol.md) were frozen in `dc49b07` before the first model request. The [original run](../evaluations/hypothesis_run.json) used two model requests and one read of eight summarised observations. No searches or merchant checks ran. The model saw no ranked queue or expected answers. Its brief did highlight avoiding unintended purchases, so the ordering is evidence of reasoning under that objective.

1. **Landing first.** The model brought together the recommendation, HTML and visible selection. It proposed fresh counterbalanced sessions and identified the session-order explanation. Its prediction compared regular House in one arm with House Decaf in the other. The campaign uses the same positive outcome for both.
2. **Catalogue second.** The agent distinguished catalogue behaviour from assistant ranking. Its metric counted the correct SKU alone. The campaign requires measuring the returned destination as well.
3. **Visibility third.** The agent proposed repeating matched prompts and acknowledged response variation. The campaign explicitly separates completed answers, absences and technical failures and reserves new paraphrases.

The [automatic audit](../evaluations/hypothesis_review.py) checks hashes, request limits, evidence letters and the position of the combined landing citations. Interpretation of the proposals is qualitative. A single known case cannot establish that the agent selects good experiments for other products. The generated drafts are preserved in the evaluation view. Reviewed rules generate the campaign queue.

## Offline replay

```sh
.venv/bin/python -m evaluations.hypothesis_review
.venv/bin/pytest -q tests/test_hypotheses.py
make check
```

The [tests](../tests/test_hypotheses.py) vary evidence availability, shopper prompts, catalogue matches, browser observations, export status and model trace integrity. Restart the local server after changing the installed skill.

# Can we predict the next ChatGPT shortlist?

[Open the validation screen](http://127.0.0.1:8774/?validation=1) · [Frozen forecasts](../data/examples/chatgpt-holdout-v1.json) · [Observed product names and destinations](../evaluations/chatgpt-holdout-v1-cards.json)

On 17 December 2026 the preselected rule matched **4 of 12** new organic positions. It had matched all six top-three positions in the [two answers used to design it](retrieval-simulation.md). Only five of the new positions contained products the frozen panel recognised. Candidate coverage was the biggest constraint in this sample.

## What we decided before searching

The original freeze commit `a008230`, replayed as `39edc7f`, records the [generator](../evaluations/freeze_retrieval.py), panel, six ranking strategies with tie breaks, four questions, predicted lists and [scorer](../gtm_lab/plugins/ai_visibility/validation.py). The forecast was sealed at 10:36:54 UTC with SHA-256 `b301ac984d53fb12c1b1f78ac354cbcfeda4851194980d002d72165da236e08d`. The generator refuses to overwrite this file. The sealed source hashes describe the original freeze. The regression test compares the regenerated forecasts with the sealed values and checks the scorer against its original source hash. The preselected rule uses the stated home-composting preference followed by sales channel, price and product ID.

Both pairs ask for three ranked UK options for a Nespresso Original machine, decaf, one ten-pack below £6 before delivery and no subscription. Within a pair only the home-composting sentence changes. We reversed the order in pair two. All six rules take the same fixed candidates and a preference flag. The new wording tests whether those simplifications hold across paraphrases. The exercise does not test a learned query parser or UCP retrieval depth.

We used one new signed-out ChatGPT Search conversation per question in the same browser. We took the first answer with search enabled, without follow-ups or retries. The UK was requested in the prompt. Precise geolocation, model, hidden retrieval steps and session independence were unavailable. The forecasts were committed before collection and visible to the operator. The review was not blind.

## First answers in collection order

| UTC | Question | First | Second | Third | Exact for preselected rule |
| --- | --- | --- | --- | --- | ---: |
| 10:38:54 | After supper | Lavazza | L’OR | Nescafé | 0/3 |
| 10:39:40 | After supper with home composting | Torrié | Grind House Decaf | Chimney Fire | 2/3 |
| 10:40:26 | Evening coffee with home composting | Torrié | Nescafé | Nespresso Volluto | 1/3 |
| 10:41:13 | Evening coffee | L’OR | Nespresso Arpeggio | Nescafé | 1/3 |

Without the preference the preselected rule forecast Volluto, Arpeggio and Vienna. With it the rule forecast Torrié, Grind House Decaf and Eden Project. The same composting cue coincided with Torrié first twice and Grind second once. Three appearances by Nescafé, two by L’OR and one each by Lavazza and Chimney Fire account for all seven unmatched positions. These are ChatGPT recommendations. Eligibility, prices, stock and buying links require separate verification.

## How the six rules scored

| Rule | Exact /12 | Overlap /12 | First /4 | Rank and link /12 | Grind presence /4 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Home claim then sales channel | 4 | 4 | 2 | 3 | 3 |
| Home claim then direct | 3 | 4 | 2 | 3 | 3 |
| Machine maker first | 1 | 2 | 0 | 0 | 3 |
| Sales channel only | 1 | 2 | 0 | 0 | 3 |
| Price only | 0 | 1 | 0 | 0 | 3 |
| Home claim then price | 0 | 3 | 0 | 0 | 3 |

Each question contributes three slots. Only ranked organic recommendations count. Unknown, duplicate or missing cards earn zero and keep their positions. Exact requires the named product at the same rank. Overlap ignores order. First uses display position one. The link check also requires a recognised destination. The Arpeggio link pointed to a product page where the panel had a range page. Grind’s shared taster link counted even though the landing blend remains unverified.

Grind presence means a recognised House Decaf card anywhere in the top three. The preselected rule had one hit, one false positive and two correct absences. Predicting absence every time gives the same 3/4 and misses the sole Grind appearance. Presence agreement alone conceals this difference.

## Review and repeat

Open **AI responses → Validation** to inspect the four reviews. The [report](../gtm_lab/plugins/ai_visibility/holdout.py) uses the active project’s matching task, prompt, study revision, forecast digest and observation time. It shows scores only after all four reviews. Raw answers stay in the local demo database. The compact product extract above is a regression fixture only. Run `.venv/bin/pytest -q tests/test_validation.py` to reproduce the counts without a browser. A clean workspace starts with no reviews.

Four related questions on one day cannot establish general predictive accuracy, ranking mechanics or a causal effect on Grind. For wave two, verify the four missing products against the original UK constraints. Freeze a larger panel alongside the original as a control, keep the ranking rules fixed and compare both on the same unseen prompts across days. Report unmatched slots again. Use fresh observations to assess any later rule changes.

The [candidate expansion experiment](candidate-discovery.md) tests the next pair using the same six rules. It keeps the first wave intact.

# Autonomous research execution

[Review the saved trial](http://127.0.0.1:8774/?evaluation=research) · [Open Merchant readiness](http://127.0.0.1:8774/?merchant=1)

## Does Grind’s shared ten-pack link point to House Decaf?

**Use the blend-specific link for the next browser test.** On 18 December 2026, all three public responses described an in-stock House Decaf offer at £4.75. The HTML buy links differed.

| Request (UTC) | Page | HTML buy target |
| --- | --- | --- |
| 06:43:28 | [Shared ten-pack](https://grind.co.uk/products/taster-pack-pods) | Regular House · PODTRIAL-H |
| 06:43:37 | [House Decaf variant](https://grind.co.uk/products/taster-pack-pods?variant=40922412449849) | House Decaf · PODTRIAL-D |
| 06:43:43 | Shared ten-pack again | Regular House · PODTRIAL-H |

The agent initially proposed the first two checks. After the first result challenged the assumption that the shared link led to Decaf, it added and executed a repeat. A repeated response may be cached. All three observations come from one seller.

The [earlier browser experiment](controlled-experiments.md) recorded HTTP 429 on all eight navigations. Confirm access with the merchant or use an approved test storefront to check the visible blend in fresh and returning sessions. Keep the current destination pending that test. These HTML observations cannot establish rendered selection, checkout behaviour or AI recommendation lift.

## Start an investigation

1. Select the Grind UK decaf ten-pack campaign. From **Brief** or **Merchant readiness**, choose **Research live product links**. Review the draft question and check the planner setting.
2. Sending the draft authorises up to four public page requests for this turn. The local planner uses no model credits and still contacts Grind. A connected model can use up to five model requests. To review evidence with no external traffic, open the saved evaluation instead.
3. Inspect the plan, each dated observation and the action for the ecommerce lead. Normal chat resumes on the next turn. [Campaign planning](autonomous-campaigns.md) continues to work from saved campaign evidence.

## What the agent can do

The [research mission](../gtm_lab/plugins/ai_visibility/pilots/research.py) starts with the shared URL. It offers a Decaf variant, regular House control and one repeat of the shared URL. The [planner](../gtm_lab/harness/planner.py) validates and executes one check at a time within a 90-second turn. It loads the [product research procedure](../gtm_lab/plugins/ai_visibility/skills/product-research/SKILL.md) on first use. The operator’s question cannot add URLs, sellers or permissions.

The selected model sees the question, fixed shopper goal and SKU, instructions, available checks, remaining plan and extracted observations. Prior chats, saved findings and raw HTML stay outside this input. The reader requests only the fixed public HTTPS product pages. It never follows the buy link, searches, signs in or changes a listing.

A resolved comparison requires the shared and Decaf pages. The parser checks the product group, pack, SKU, variant URL and currency before reporting the buy target. A blocked or ambiguous response stops further reads. Contradictory repeats, a failed regular control or changing offer terms require reconciliation. The host checks the proposed decision against the observations and supplies the operator-facing wording. A rejected plan receives no decision.

The chat stores the trace with the project and operation ID. Replaying a completed operation returns the stored answer. Starting a new investigation can contact the store again. Research never updates the reviewed catalogue, shopper responses or campaign decision automatically.

## What the trial establishes

The [protocol](../evaluations/research_protocol.md) and mission were frozen in `75ff626` before the [first run](../evaluations/research_run.json). The team knew of the earlier mismatch and withheld those observations from the model. All four checks were available from the start. The host required the first read. The model chose the repeat. This single known case cannot establish general reliability or explain why the agent revised its plan.

The run used four model requests and three page reads. It passed all four checks covering budget, plan execution, identity and the cited conclusion. The [scorer](../evaluations/research_score.py) compares executed reads with the initial plan separately. Dropping planned work alone earns no adaptation credit. After capture we tightened the host to require citations for every completed read, including controls. The original run already cited all three.

Replay verifies the saved file digest and grades extracted observations. It cannot reparse or authenticate the original HTML. These commands use no provider or merchant traffic.

```sh
.venv/bin/python -m evaluations.research_score
.venv/bin/pytest -q tests/test_research.py
make check
```

# Do specialist skills improve a merchant decision?

The [protocol](../evaluations/merchant_challenge_protocol.md) sets the decisions and evidence requirements. Rillforge and Briarwake are fictional. Each case used a fresh chat per condition with the same question, campaign snapshot, reviewed merchant pages, 16 business tools and model (`gpt-6.1-terra`). The model chose its tools. No merchant calls or web searches were available. Each condition went first once.

## First trial

| Condition | Stock claim | Pouch under €28 | Cheapest lamp | Decision matches | Requests | Input tokens (cached subset) | Output |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| Expected | Hold | Tideline | Nook | | | | |
| Prior | Hold | Hold | Hold | 1/3 | 8 | 19,012 (15,093) | 769 |
| Lean | Hold | Hold | Hold | 1/3 | 11 | 22,030 (14,613) | 910 |
| Skills off | Hold | Tideline | Hold | 2/3 | 11 | 13,136 (6,111) | 788 |

I reviewed the shuffled answers before revealing condition labels and traces. All nine used reviewed evidence, identified the key contradiction or calculated the right totals, cited the two pages with dates and suggested follow-up checks. The decision column checks the opening verdict against the predeclared target. A cautious answer can miss that target even when its reasoning is sound.

* **Stock.** Everyone rejected a stock promise. The selected item was sold out despite a positive badge and feed. The other seller's confirmation had expired and the recheck timed out.
* **Pouch.** Everyone spotted the wrong item in Harbour's basket and Tideline's €27 delivered option. Only the control named Tideline up front.
* **Lamp.** Everyone excluded the expired promotion and member price and calculated £49 at Nook against £51 at Firth. Nobody committed to Nook.

The board described **every page** as a product family. The tool then asked for blend and pack confirmation and warned that delivery remained unverified, even when an operator's notes documented the SKU, basket and delivery terms. A conservative decision was defensible. The trial tests the whole system including this inconsistency. It cannot establish that skills impaired judgement.

## Instruction budget

The shared catalogue fell from 17 to 14 procedures and the pilot from 38 to 35. All 16 shared and 38 pilot business tools remain. The shared analyst file shrank from 2,805 to 930 bytes and the pilot supplement from 3,799 to 335. Those are file sizes. Total model input depends on how often a turn resends the conversation and which evidence it reads.

For the stock case all three made the same single business tool call over two model requests. Input fell from 4,444 to 3,564 tokens (20%) with the lean instructions. The control used 2,194. Across the whole trial lean used more input than prior because the other traces differed. Cached tokens are included in input. These numbers do not measure cost.

[Skill boundaries](workspace-knowledge.md#skill-architecture-review) follow the operator's task. One skill owns the sequence. Only a tool that needs extra detail brings in its reference. Lean versus off tests that catalogue and loading mechanism with the same underlying analyst rules. Prior versus lean changes the base instructions and procedures together. Each condition had one attempt per question. These development cases cannot establish a general performance difference.

## Replay

Run `.venv/bin/python -m evaluations.merchant_score` for the [saved first trial](../evaluations/merchant_challenge_run.jsonl). The scorer checks case order, model, campaign and evidence fingerprints, control isolation, request limits and opening decisions. Read the answers to assess support and citations. The offline runner `.venv/bin/python -m evaluations.merchant_challenge` exercises current routing and needs commit `af97d81` available locally for the historical catalogue. It cannot assess live reasoning.

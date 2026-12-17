# Campaign orchestration

In **Brief**, choose **Review campaign in chat**, select a shopper and send the suggested question. Offline mode runs locally. A chat run stores a trace with the existing project and conversation. Expand **Workflow** to see the checks and evidence used. Use the linked questions or decision screen for the human step. Ask again after recording new evidence. Older answers retain the earlier snapshot.

## Decision path

The installed `orchestrate_campaign` tool invokes a bounded sequence of read-only handlers against one project snapshot. The agent chooses the tool. The coordinator chooses the internal steps. No internal step invokes a model, contacts a merchant, changes a campaign record or authorises publication. A failed handler causes an incomplete run. The snapshot digest covers campaign and project identity, shopper, digital coverage, merchant evidence, decisions and captures. The harness also versions the installed instructions and skills.

| Evidence | Next decision |
| --- | --- |
| Missing objective, product or market | Ask for the first missing detail. Use the project setup flow to supply it. |
| Reviewed incompatible endorsement, conflicting fit annotations or a risk to another shopper | Hold the change. Resolve product and shopper fit before optimising visibility. |
| No supported intervention | Check supplied claims, request missing sources or identify the next planned answer for the selected shopper. Pending answers stay unknown. |
| Completed selected baseline and a supported change in annotated fit | Propose a matched retest. The comparison depends on supplied annotations. It cannot independently verify free-text claims. |
| UK Grind decaf campaign with eligible matched recommendations | Prioritise hypotheses using the existing product matches. A landing hypothesis triggers merchant, simulated impact and staging checks. The leading hypothesis and decision brief must share a supporting task before a draft test reaches review. |
| Existing staging decision | Preserve its status. Evidence changes can require fresh review. Any approval covers isolated staging only. |

The bundled Grind brief asks about Ocado wording. The saved demo also has a ChatGPT recommendation pointing at a shared Grind product page. This second finding warrants a separate scope decision. The exploratory task contributes no planned answers. A fresh installation without the exploratory evidence requests baseline collection first. The brand-specific storefront analysis is only available for the supported UK campaign.

## Blind decision trial

[Open the saved comparison](http://127.0.0.1:8774/?evaluation=orchestration). The [protocol](../evaluations/campaign_protocol.md), fixture and checks were committed in `82949dd` before one live model run. The model saw the fictional Fablepin brief and generic guidance. It could consult seven portable tools, without the coordinator or reference answer. Both the claim comparison and product sheet derive from the same synthetic evidence.

The model used five requests. It chose campaign planning, coverage, wording and source checks in that order. It rejected a 65 mm promise because the assembly sheet specified 45 mm and the shopper needed 60 mm. It distinguished one mention from an endorsement and left the other planned answer unknown. It requested human verification. It omitted the synthetic nature of the observations, missing one of four answer criteria. The expanded analyst guidance and local review warning address this omission. Only offline tests cover that change.

The original trace grader passed six of seven checks. Its reproducibility check compared a Python tuple in the plan with a JSON array on disk. Serialising the replay to the same wire format yielded seven of seven on the unchanged [transcript](../evaluations/campaign_run.json). The answer review is bound to the transcript digest and remains three of four. This is a single case and a qualitative review, with no estimate of cross-category reliability.

## Offline reproduction

Run from the project root with the local environment installed.

```sh
.venv/bin/python -m evaluations.campaign_trial
.venv/bin/python -m evaluations.campaign_review
.venv/bin/pytest -q tests/test_orchestration.py tests/test_hypotheses.py
make check
```

The first command runs the installed coordinator in a temporary workspace. The second checks the saved live trace and rebuilds the comparison JSON using an offline control. The tests exercise stale and deferred decisions, revision changes, missing inputs, evidence tampering and tool failures. No paid connection is needed.

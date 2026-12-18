# Autonomous campaign planning

Open **Plan and run campaign checks** from a new chat or the project brief. Choose the shopper under conversation settings and check the model selector. Send the request to run a single investigation. The next turn returns to ordinary chat. To compare the outcome, open **Review campaign in chat** in the brief and use the offline coordinator.

## What runs

The model proposes an ordered sequence of installed checks. The host validates the sequence, loads the associated skill, executes the first read and returns compact evidence. The model sees the outstanding plan and may keep, revise or end it. At most four unique reads and five model requests are available within 90 seconds. An explicit stop before the remaining checks counts as a revision. Reading the linked procedure is automatic.

The host checks the proposed decision against both the cited checks and the entire observed record. For example, a model cannot omit a conflicting fit result from its citations to advance a change. The app writes the operator instruction using the validated decision code. The model does not supply the displayed prose.

| Boundary | Authority and evidence |
| --- | --- |
| Project and shopper | The server resolves the active project, conversation, shopper and selected provider. A new operation takes a fresh snapshot. Previous turns and the coordinator’s output are withheld. |
| Plan and execution | The [harness](../gtm_lab/harness/planner.py) admits only the [mission’s](../gtm_lab/plugins/ai_visibility/autonomous.py) scoped read-only handlers. Plan text cannot register tools. Offline mode uses a local policy through the same validation path. |
| Evidence | Reviewed labels count only for the selected shopper’s planned slots. Incompatible endorsements across shoppers are a safety signal. Wording checks rely on supplied annotations. They do not verify free-text claims independently. |
| Decision | The planner selects a supported handoff. Missing scope, incomplete coverage, conflicting claims and unresolved fit require further work. A retest requires a completed shopper baseline, source and useful fit change. |
| Merchant | A Grind draft requires a leading landing hypothesis and a supporting task shared with the decision record. Prior decisions remain with the operator. No automated staging, publication, collection, web search or merchant changes occur. |
| Recovery | The scoped SQLite operation stores the terminal trace, including completed checks on handled errors. Replaying the same operation returns the saved result. An interrupted process can leave a pending operation. Inspect it before starting a new run. No automatic retry or background resumption. |

A saved review describes its snapshot. Check the current decision screen before acting. The offline Grind policy prioritises the storefront investigation for a broad question. A specific wording request focuses on the listing when there is no prior decision history. The local policy handles a limited set of questions. Live planning can select a different supported path.

## What the trial tested

The [frozen protocol](../evaluations/autonomous_protocol.md) at `653b6a5` preceded one [saved live trial](../evaluations/autonomous_run.json). The fictional Rillfold campaign had a supported size claim and two of three synthetic answers reviewed. One omitted the product and the other mentioned it. The agent selected coverage, copy, sources and the next unanswered task. It cited coverage and the next task when returning P3 for human collection.

The published comparison records the offline policy at the time of that trial. Later safety gates require applicable coverage and copy checks before a handoff; a fresh offline replay can therefore use a different sequence while the sealed live transcript remains unchanged.

The model met all six criteria using five requests and four reads. It kept its initial plan. The [separate Grind research trial](autonomous-research.md) tests whether a new observation leads to a revised plan. The local policy and reference coordinator agreed on four of four cases. Both use the same underlying product and coverage tools.

| Offline input | Expected and observed outcome |
| --- | --- |
| Original campaign | Collect P3 |
| Market removed | Clarify market |
| Size evidence contradicts proposed copy | Hold wording |
| Third answer reviewed | Propose a matched retest |

Open [the comparison](http://127.0.0.1:8774/?evaluation=autonomous) to inspect the plan, sources and results. The live transcript is bound to its digest. The following commands reproduce the local run and score without a provider.

```sh
.venv/bin/python -m evaluations.autonomous_trial
.venv/bin/python -m evaluations.autonomous_score
.venv/bin/pytest -q tests/test_autonomous.py tests/test_workspace.py
make check
```

## Test boundaries

The [planner tests](../tests/test_autonomous.py) exercise a scripted change of plan, twelve invalid or interrupted sequences, a handler failure, five transcript mutations, a withheld conflict, a repeated operation and a deferred decision invalidated by changed scope. The [workspace tests](../tests/test_workspace.py) cover streaming, mode isolation, cross-project requests and disabled personal access. These checks establish behaviour for the named cases. They do not measure model reliability across categories, cover every concurrency schedule or validate real-world visibility lift.

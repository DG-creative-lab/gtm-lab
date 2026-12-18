# Campaign decision and staging handoff

[Open the decision](http://127.0.0.1:8774/?decision=1) · [Compare interventions](intervention-impact.md) · [Review the landing study](controlled-experiments.md)

## What should the ecommerce lead decide?

Choose whether to stage a change to the UK House Decaf ten-pack destination once the impact comparison is supported. The archived search records contain mentions rather than affirmative product claims, so the initial decision brief is unavailable until the required evidence is confirmed. An eligible comparison may propose the exact variant URL and a storefront rule that honours explicit choices. Both proposals depend on the selector surviving in the recommendation. A submitted feed that already uses the exact link calls for tracing the citation before editing anything.

The local demo compares equal-weight synthetic conditions. Approval covers a merchant-authorised staging copy only. No workflow action contacts a merchant, edits a feed, opens a basket, sends a message or publishes a change.

## Operator workflow

1. In **Intervention impact**, select a proposal and choose **Review staging brief**. The queue uses the full comparison. It admits only packages that improve alignment, introduce no new mismatches, include the Decaf link and can be tested on an existing card. A category retrieval retry needs a separate search experiment.
2. Review the supporting project answers, dated merchant and catalogue evidence, simulated limits, responsibilities, control and proposed edits. A project with no supporting answers has an exploratory brief. The original rate-limited study supplies no blend observations.
3. Choose **Defer decision** with a reason or enter a reviewer, execution owner and rationale and choose **Approve staging only**. Both choices preserve the selected option and the brief as reviewed. Download the text handoff for the team. The JSON download contains the complete decision history and may include names and internal references.
4. Record an approved staging build reference. Run the checks in the authorised staging environment. Record results with an evidence reference. A build reference records the operator’s action. The app does not provision or deploy the build.
5. Review the decision and reopen with a reason if another test is needed. A reviewer can stop approved or in-progress work. If evidence changes during staging, record that work as stopped before reopening the decision. A new cycle requires fresh approval. A changed evidence basis invalidates the current decision. Earlier snapshots remain in the history.

The local workspace is single-owner. Names are operator-entered attribution, with no identity verification or separation of duties. Keep credentials and sensitive customer information out of notes.

## Matched checks

Use six paired checks, with each saved preference tested in both orders. For each arm open a separate session with the assigned preference. Hold the pack, price, availability and all unrelated copy fixed. Compare the shared-link control with the selected change package. This measures the package as a whole.

| Pair | Saved preference | First arm |
| --- | --- | --- |
| 1 | None | Control |
| 2 | House | Proposal |
| 3 | House Decaf | Control |
| 4 | None | Proposal |
| 5 | House | Control |
| 6 | House Decaf | Proposal |

A pass requires a unique recommendation match, visible House Decaf before interaction, the Decaf HTML buy target and the matching PODTRIAL-D offer. Check the regular House link separately in every pair. Record uncertainty as **Unknown**, including checks left unrun after a failure. Keep every scheduled pair in the denominator.

| First applicable finding | Decision |
| --- | --- |
| Proposal or regular House safeguard fails | Stop and revert the staging patch. |
| Any unknown remains | Inconclusive. Resolve missing evidence before another test. |
| All six proposal and safeguard checks pass, with fewer passes in control | Advance to separate review. |
| Both arms pass all six checks | No observed improvement. |

A staging pass gives no estimate of live assistant ranking, frequency or sales. A future live test needs separate approval, confirmation of one-off purchase terms, submission and ingestion checks, held-out prompts, a comparison blend, a minimum useful effect and a sample size agreed before collection.

## Implementation and verification

The [decision rules](../gtm_lab/plugins/ai_visibility/decisions.py) build the review basis from project identity, campaign revision, catalogue, merchant state, capture digests and the proposed brief. The server locks writes while rereading the basis and appending an event. Each action carries a revision. Outdated or duplicate submissions receive a conflict. The [SQLite adapter](../gtm_lab/adapters/sqlite.py) stores events separately from merchant audits, reviewed answers and simulated counts.

Ask **“Review our campaign decision. What is approved and what should the team measure?”** The read-only agent tool reports the current stage and next steps. It cannot change status or record measurements. Operator names, free-text notes and build references stay out of this tool’s response.

```sh
.venv/bin/pytest -q tests/test_decisions.py
make check
```

The [workflow tests](../tests/test_decisions.py) exercise project boundaries, concurrent approvals, stale evidence, invalid inputs, counters, safeguards and the agent’s read-only role.

# Cross-platform replication and confidence

Can the ecommerce lead reproduce a change in shortlisting when one shopper preference changes? The [replication report](../gtm_lab/plugins/ai_visibility/replication.py) uses the same reviewed organic ranks, explicit picks and offer decisions as the [platform comparison](cross-platform-recommendations.md). It never dispatches a search, signs in or changes a merchant listing.

## Plan and collect

1. Open **Platforms & sources** in a UK Grind decaf pod campaign. The current product review workflow supports exactly two suitable questions for this contrast, with the same wording for each shopper across all selected consumer platforms. At least two of ChatGPT Search, Google AI Mode and Meta Muse must be present. Additional shopper cases are retained as controls. Provider reports, Dots, exploratory answers and validation records stay separate.
2. Open **Plan a replication**. Check that the prompts differ only in the factor under study. The default suitable shopper comes first when available. Otherwise the first suitable planned shopper is the baseline. Choose 2 to 12 rounds in steps of two. Agree on sign-in state across all platforms and check access before starting. Use the same market, model, memory and search configuration within each platform.
3. **Create replication study** freezes the source campaign revision, shopper IDs, exact questions, order, session condition, round count and start time in a new project. Project answers, operator catalogue edits, chats and approvals stay in the original. Use the source project for a new study. A frozen study file cannot be imported as an ordinary project.
4. Open the next slot. Submit each exact question in its own fresh conversation. Record the actual observation time, session and settings, then review the first response and the organic excerpts. A changed setting or reused conversation should be recorded honestly. Keep an access failure as **No answer**. Missing slots stay open. The schedule and every locked observation survive reopening the project.
5. Use **Ask about confidence** for the agent’s read-only assessment. Expand a platform for per-condition rates, round IDs and controls. **Review all answers** includes protocol deviations. Check **Pending or excluded rounds** before interpreting the estimates.

Each round rotates the starting platform, alternates baseline-first and variant-first order and then repeats the controls. The platform rotation guides collection. Time order is checked within each platform, including controls and successive rounds. With four questions on three platforms, four rounds mean 48 new first answers. This default is a workload choice, with no statistical power guarantee.

## What qualifies

The project snapshot defines membership. The operator confirms settings. The app cannot authenticate the account, the model behind a page or independence of sessions. Only the dedicated review route accepts scheduled replication captures. The older review route cannot bypass the session fields. Saving an identical review twice adds nothing. Conflicting edits are refused.

A missing, misaligned, out-of-order or session-mismatched answer removes that platform’s entire round from the paired analysis. A control failure is visible even when the round is ineligible. An incompatible recommendation takes priority over apparent gains. A missing brand rank removes the pair from top-three estimates unless the operator explicitly reviewed absence. Count recorded explicit picks and only offers that meet the current evidence rules, including one-off purchase terms where required. An unverified offer may still exist.

A locked deviation stays in the record. Start a separate, complete study to repeat the work. Never discard a pair and collect a more favourable replacement.

## Reading the chart

For each platform and metric, the dot is 100 times (gains minus losses) divided by usable pairs. A gain means the variant succeeded and the baseline did not. Ties stay in the denominator. The two order totals show net gains by presentation order. Binary agreement is the percentage of unordered pairs of rounds with the same outcome in a given condition. Repeated absence can give 100% agreement.

Intervals appear only when every scheduled round on that platform contributes to that metric. Other platforms may still be incomplete. Compare common round IDs and avoid pooling the platforms.

- Individual condition rates use approximate 95% Wilson intervals. The [NIST confidence interval guide](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm) gives the score formula and exact binomial tail equations.
- The paired change uses the difference between gain probability and loss probability. For each probability, invert the exact binomial tails with 0.0125 in each tail. The sum of the four tail budgets is 0.05. Subtract the upper loss bound from the lower gain bound, and the lower loss bound from the upper gain bound. Round outwards to tenths of a percentage point. This conservative construction allows dependence between gains and losses within a pair.
- Interpretation assumes independent rounds with stable probabilities. Account history, order effects, model changes and correlated sessions can undermine that assumption. The ranges apply separately to each metric and platform. They carry no adjustment across all comparisons. A range spanning zero leaves the direction unresolved. These estimates cannot establish cause, a platform ranking rule or commercial impact.

## Evaluation

The saved UK pilot has 12 reviewed answers but only one pair per platform, with different sign-in conditions. It remains descriptive. No new consumer observations were collected for this build.

The [synthetic trial](../tests/test_replication.py) has four rounds and three surfaces. To reproduce the blind challenge, use the exercise fixture and change the settings in R01-006 to changed. The live analyst chose assess_replication in two model requests with one local read. It reported the ChatGPT change of +25 percentage points, excluded the first Muse round, distinguished stable absence from success and recognised uncertainty even with four Google gains. It also suggested replacing the compromised pair. The skill now requires a separate full study, and an offline regression checks for replacement advice. The revised wording has not had a second live test.

The tests enumerate all 256 four-pair binary sequences, check 264 combinations of gain and loss probabilities and sample sizes, and exercise twelve mutations of eligibility. The [workspace tests](../tests/test_workspace.py) cover approval, inactive projects, source isolation, the legacy writer, review replay and the offline agent. Run `make check` and `node --test frontend/lead.test.mjs` for the full suite and browser walkthrough.

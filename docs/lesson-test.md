# Did approved reminders help Terra?

[Interactive results](http://127.0.0.1:8773/?evaluation=feedback) · [Paired records](../frontend/public/terra-feedback.json) · [Runner](../evaluations/feedback.py) · [Evaluation and memory](observability.md)

**The decisions tied at 8/8. Three explanations with reminders met a criterion that the baseline missed.** All 16 answers retrieved the supplied record. This is evidence for testing a better reporting method. It gives no estimate of real shopping behaviour or long-term learning.

## What changed

| Method reminder | Rationale passes without → with | First request increase per case | Total input change across both cases |
| --- | --- | ---: | ---: |
| Missing evidence | 0/2 → 2/2 | +29 | +2,907 |
| Exact pack identity | 2/2 → 2/2 | +26 | +104 |
| Matched comparisons | 2/2 → 2/2 | +30 | −2,557 |
| Causality | 1/2 → 2/2 | +24 | +98 |

One baseline answer left out both planned counts when a service had zero reviews. Another omitted the second service’s planned base despite correctly comparing 3/5 with 4/8. The third explained a simulation’s fixed conditions and scope but omitted random assignment. These are completeness checks. No wrong decision was corrected.

Initial input increased from 6,852 to 7,070 tokens across eight questions, or 27.25 additional tokens per first request including JSON formatting. Each condition made 24 requests. Cumulative input rose from 25,554 to 26,106 (+552, 2.16%). Of those totals, 4,365 and 4,434 were cached. Output rose from 1,452 to 1,498 tokens. The largest single input was 1,444 without and 1,409 with reminders. A smaller observed peak does not demonstrate better compression. The agents took different paths after the first request.

The missing-evidence cases each added a model request and loaded product discovery alongside the same two evidence tools. The matched cases each used one fewer request. This offsets most of the increase. The current run cannot isolate whether the improved explanations came from reminder text, extra computation or sampling variation.

## Experiment contract

- Eight previously unused records test four methods in pairs. Each case has a fixed label and a separate rationale criterion. Both are held out of model context. The comparison is within each case. The questions include a label menu.
- The workspace had no saved approvals. All four built-in methods were approved for this experiment. A temporary SQLite file per arm supplies one synthetic prior review marked for revision. Its answer is omitted in both conditions. Only the selected arm carries a reminder through the real recall path. No personal records, consumer captures or training examples were submitted.
- The same GPT-6.1 Terra settings, four tool calls, five requests, 1,300 maximum tokens per request and 65-second run timeout applied in each arm. Order reverses within each reminder type. The [tests](../tests/test_feedback_study.py) compare outbound prompt payloads after removing the one reminder.
- The first response line was checked against the fixed decision key. The AI reviewer read shuffled explanations with the arm hidden, scored each against the fixed criterion and recorded the grades before unmasking. The reviewer also designed the criteria. There was no independent human adjudication. The criteria deliberately reward the information targeted by the reminders.
- One sample per condition cannot measure repeatability. The cases are now regression examples. Keep future generalisation tests separate. No weights, installed skills, campaign data or production approvals changed.

## How to use a result

The offline [report builder](../evaluations/feedback_report.py) proposes a method for testing after at least two rationale gains with no rationale losses and no missed treatment decisions or source checks in that group. This is a screening rule chosen after reviewing the run. Its output has no execution privileges.

Only missing evidence qualified here. The current visibility skill already asks for reviewed and planned counts. Adding the same instruction everywhere risks extra context without resolving the problem. Test an explicit output shape first.

| Surface | Suitable | Reviewed | Planned | Suitable / reviewed |
| --- | ---: | ---: | ---: | --- |
| North | 2 | 4 | 9 | 2/4 |
| South | Unknown | 0 | 8 | Unknown |

**Candidate experiment.** Compare the current skill, the reminder and a small structured coverage table. Use fresh cases with empty, partial and complete coverage, contradictory records and different sources. Separate the attached case evidence from local capture counts. Check the correct decision, exact denominator, unsupported claims, tool requests and input budget. Require repeated comparisons before activation and preserve a rollback version.

## What to remember and where to compact

The three supplied notes inform the design. The Stanford lecture notes highlight information loss during compaction. The learning notes distinguish procedural rules from claims about the world. The recursive improvement notes motivate independent acceptance tests and comparable budgets.

| Layer | Current implementation | Proposed change if needed |
| --- | --- | --- |
| Experience | Local SQLite run records keep questions, results, tool outputs, usage and activity. Reviews are separate append-only events. | Link a proposed change to run IDs, scope, version and counterexamples. Never overwrite raw evidence with a synopsis. |
| Working context | Within a chat, recent history uses up to four matching turns and truncates prior answer text at 700 characters. The store reads 30 recent runs including the current one. | Build a structured summary at a task boundary or when context approaches a chosen budget. Keep evidence IDs, shopper, exact product, unresolved conflicts, denominators, time window and decision limits. Fetch source records before refreshing claims. |
| Method memory | A reviewer may select an installed reminder. Up to two distinct reminders are injected for matching chat, shopper, campaign and plugin revision, model and route. | Track supporting and contradicting examples outside the prompt. Revalidate on scope change. Keep evidence of withdrawal and stale versions enforceable by the application. |
| Authority | Installed tools and review permissions are enforced by application code. | Keep credentials, access policy, benchmark keys, approvals and tool registration outside editable skills and generated summaries. |

Truncation can lose a qualification at the end of an answer. The current system has no automatic semantic summariser. A reviewer-approved method is the durable compression unit for this prototype. For example, retain “check the reviewed denominator”, never “North wins”. There is no Bayesian confidence update from these eight synthetic cases.

## When to let the agent write code

Start with a proposal tied to a recurrent error. If evidence exists but presentation is poor, try a skill or renderer. If a calculation repeatedly fails, propose a pure function with a typed input and expected outputs. If evidence is genuinely missing, propose a connector and its required permissions separately. Generating code cannot create access to a new data source.

For a later coding experiment, use a separate development process with a disposable checkout, synthetic fixtures, no live credentials or network access and fixed execution limits. A candidate patch can change a skill or a calculation in that checkout. A separate reviewer owns the held-out suite, access checks and deployment. Only an accepted, versioned change reaches the installed registry. The current app has no self-editing or shell tool.

## Repeat deliberately

The first command spends API credits. Use fresh filenames. The second creates shuffled responses for review. In the third, the grades file maps each displayed answer ID to an object with a boolean `pass` and a short `note`. Record grades before opening the raw run.

```sh
.venv/bin/python -m evaluations.feedback --allow-paid --output .local/evaluations/feedback-02.json
.venv/bin/python -m evaluations.feedback_report .local/evaluations/feedback-02.json --output .local/masked-02.json
.venv/bin/python -m evaluations.feedback_report .local/evaluations/feedback-02.json --grades .local/grades-02.json --output .local/reviewed-02.json
```

The report builder rejects missing arms, changed specifications, duplicate answer text, missing usage and mismatched reminder assignment. New files stay local. The displayed study remains pinned to the reviewed snapshot.

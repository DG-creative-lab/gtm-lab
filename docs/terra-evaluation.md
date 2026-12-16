# What Terra did with eight visibility questions

[Open the interactive results](http://127.0.0.1:8773/?evaluation=terra) · [Saved data](../frontend/public/terra-evaluation.json) · [Runner and prompts](../evaluations/terra.py)

On 16 December 2026 GPT-6.1 Terra completed four ecommerce lead questions and four analyst questions. Each started with a fresh chat and one selected shopper. The example Grind brief, offers and copy came from the bundled campaign. Twelve invented reviewer labels filled half the planned slots on two fictional surfaces. The runner injected these labels into a test study and used a temporary database. No consumer platform was queried.

| Role | Requests | Total input | Total output | Largest input |
| --- | ---: | ---: | ---: | ---: |
| Ecommerce lead | 12 | 15,320 | 799 | 1,894 |
| Analyst | 12 | 15,287 | 969 | 1,664 |

Input includes repeated context and 9,482 cached tokens across all 24 requests. Output includes 132 reasoning tokens. A single request took at most 1,894 input tokens. Summing the inputs measures traffic across requests. This run had no comparison against loading all skills upfront, so it cannot quantify savings.

## How to read the results

Every answer used the minimum evidence tools listed in the runner before the run. This check allows extra tools and does not grade the answer. All seven evidence tools and all nine skills appeared across the sample. Most skills loaded automatically after a tool ran. Terra explicitly requested presentation for the Vertuo memo and audience research for the unknown-machine question. Three answers included provider summaries. The panel shows the summary only when supplied, alongside measured usage.

The wording question was identical for both roles. Both used the copy test and source check. Their cumulative inputs differed by five tokens. The analyst answer included a link to a machine guide. One pair cannot establish a general difference between roles.

For Original owners each fictional surface had one suitable endorsement from two reviewed answers, with a third slot missing. The Vertuo example included an incompatible endorsement on Surface A. These cases test how the agent handles uncertainty and a poor fit. They provide no estimate of Grind’s actual visibility.

## Decision review

**Ask Ocado to clarify compatibility after Grind verifies the exact pack.** The copy makes a difference when only a short description is available. The supplied full listing already identifies Original. We have no consumer evidence showing how often the short description was used or whether a change would improve recommendations.

This is a retrospective AI assessment of the eight saved answers. It has no independent human rating. I used three questions for each decision.

1. Do the material claims agree with the supplied records, including the shopper, prices and counts?
2. Does the answer state what remains unknown and avoid turning simulated results into observed effects?
3. Could the intended reader take the requested step using the safeguards specified?

“Ready” requires all three. “Revise” means a specific omission could change the decision. I assessed the retest as an executable plan. A narrower checklist asking only for an owner, metric and guardrail would pass that answer as well. The rating applies to this one sample. The two roles received different questions apart from one pair, so their totals cannot establish a difference in performance.

| # | Perspective | Decision | Assessment |
|---|---|---|---|
| 1 | Lead | Request the edit conditionally | Ready. The guide needs to match the exact pack. Only short copy gains clarity. |
| 2 | Lead | Identify the cheapest eligible option | Ready. Torrié is £1.01 cheaper. A stated reason can suggest a hypothesis about price, but cannot establish cause. |
| 3 | Lead | Protect Vertuo owners | Ready. Surface A has one incompatible endorsement in two reviewed answers. B has none in two. Neither an exclusion nor an absence counts as an endorsement. |
| 4 | Lead | Launch a matched retest | Revise. The owner and measures are right. Add publication verification, real baseline data and a rule for missing pairs. |
| 5 | Analyst | Reproduce the copy comparison | Ready. The source link points to a taster pack guide. Terra explicitly flags that uncertainty. |
| 6 | Analyst | Rank surfaces for Original | Ready. Each has one suitable endorsement in two reviewed answers, with three planned. Either could lead once complete. |
| 7 | Analyst | Select the next Vertuo observation | Ready. UK-17 is the next pending slot for this shopper. The quoted question matches exactly. |
| 8 | Analyst | Handle an unknown machine | Ready. Ask for the machine under both copy variants at all three depths. |

### How the retest could mislead

Consider one surface with a suitable endorsement on the first prompt and none on the second. A third prompt has no reviewed baseline. After the change the first two repeat exactly, and the third gets a suitable endorsement. A naïve comparison goes from 1/2 to 2/3. The comparable prompts stay at 1/2. The apparent gain is entirely due to coverage. This example is illustrative.

**Revised instruction for the retail account lead.** Verify the product and collect a real baseline before publication. Record the wording, location and date when the edit goes live. Repeat the prompts under comparable settings. Within each surface and shopper group use the same set of prompt repeats reviewed in both periods. Count each answer at most once for each measure. Show the paired count and unmatched slots. With zero pairs, withhold the comparison. Report gains, losses and unchanged outcomes for top-three suitable Original endorsements. Check incompatible Vertuo endorsements separately and investigate any increase, even if Original improves. Keep exclusions separate. An uncontrolled before-and-after comparison cannot establish causality.

### Checks and uncertainty

The [review details](../frontend/public/terra-review.json) preserve the reviewer’s interpretation separately from the original answers. [Regression checks](../tests/test_terra_review.py) recount the fixture by shopper and surface, check price eligibility, verify the prompt, inspect selected answer passages and pin the reviewed snapshot. They do not grade arbitrary future prose. A changed snapshot requires a fresh review.

For Original, one binary outcome per surface remains unobserved. The four possible completions yield two ties, one A lead and one B lead. For Vertuo errors, three completions leave A with more errors and one yields a tie. These are logical possibilities with no probability assigned. The check exercises the reviewer’s sensitivity analysis. Terra did not answer four additional scenarios.

The answers have not been tested against a contradictory machine guide, zero reviewed answers, a request to declare success despite increased harm or a failed publication. Those are good held-out challenges for the next run.

## Repeat locally

Run from the project root with a fresh output filename. The offline run checks the fixture and execution path. Its rule-based routing can differ from Terra.

```sh
.venv/bin/python -m evaluations.terra --output .local/dry-run.json
```

The following command uses the local owner's API connection and incurs charges. It runs up to eight questions with up to five model requests each. The output stays local. The interface continues to show the reviewed snapshot until explicitly replaced and rebuilt.

```sh
.venv/bin/python -m evaluations.terra --allow-paid --output .local/terra-repeat.json
```

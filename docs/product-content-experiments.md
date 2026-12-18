# Product content and recommendation experiments

Open a completed UK Grind replication and select **Platforms & sources → Product content and recommendation experiments**. You can also open the experiment from the [variant citations comparison](variant-citations.md). The analyst reads saved answers and prepares the design. Only the reviewer can save choices or create the separate occasion study.

## What prompted these tests?

On 18 December 2026 the Grind study had 48 reviewed responses. Of the 12 compatible-machine responses with a home-composting preference, Torrié and Grind each received six explicit picks. Open a wording category to see the matched response IDs.

| Wording near the choice | Torrié | Grind |
| --- | ---: | ---: |
| Certification | 5/6 | 1/6 |
| One-off terms | 4/6 | 3/6 |
| After-dinner flavour | 6/6 | 6/6 |

These English phrase matches can overlap or miss paraphrases. Explanations can be written after a choice. They cannot tell us which sources a platform read or why it ranked an offer. All 24 compatible-machine prompts mentioned after dinner. Test that shared assumption first.

## Does mentioning after dinner change the recommendation?

Expand both questions and review the exact wording. **Create occasion study** freezes a new project after confirmation. It starts with zero answers. The original answers stay in the source project. No searches run automatically.

- The neutral question removes only “ for after dinner” from the home-composting question. Both ask for a single ten-pack under £6 before delivery, without subscribing, for a UK shopper using Nespresso Original.
- In the demo, four rounds on ChatGPT Search, Meta Muse and Google AI Mode give 12 pairs and 24 machine controls (unknown machine and Vertuo). Use a fresh signed-in conversation for every answer. Follow the alternating order and keep account settings fixed within each platform.
- Capture and review all 48 responses. Open the experiment again in the new project. Missing answers, protocol issues or incompatible recommendations hold back scoring.
- The primary outcome is the change in explicit Torrié picks from neutral to after dinner, separately for each platform. Track Grind independently. A gain means the brand was picked only after dinner, a loss means only in neutral, and a tie means both or neither. First position alone earns no pick.
- Read the paired percentage-point change with its conservative 95% interval. Four pairs per platform offer limited precision. An interval spanning zero leaves direction unresolved. The calculation assumes independent rounds. Shared account history, timing and order can affect responses.

## Would clearer product cards change a reviewer's choice?

Choose **Start local review**. The demo compares House Decaf and Dark Decaf with a fixed Torrié ten-pack. Each Grind blend appears four times. For each factor the same sentence appears once in the details and once in the summary. The other factor stays in the details. Brand order, price, pack and URL stay fixed within the pair. Repeats are separated and the sequence is reproducible for the project.

1. **Certification prominence** moves a qualified note about Grind’s brand article. The exact pack still needs confirmation.
2. **Purchase clarity** moves hypothetical buy-once wording. Confirm price and purchase terms before publishing any claim.

Choose Grind, Torrié or neither on each comparison. Saving records one complete review against the current design. The report shows each SKU’s choices and the count of Grind picks per factor. The application rejects stale submissions and duplicate saves. Choices stay outside the platform evidence. One reviewer can remember earlier cards and knows the hypotheses, so treat a switch as a lead for further testing.

Before a live content trial, verify product claims, confirm that each link opens the correct blend, choose one change and define the sample size and decision rule. Confirm exposure where possible. Track explicit picks, exact citations and correct landings separately. The card review provides no estimate of platform lift or sales.

Run `make check` for the [paired scoring and isolation tests](../tests/test_content_experiments.py), workspace checks, agent routing, formatting and production build.

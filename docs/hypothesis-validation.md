# Do Grind’s links open the right decaf blend?

A catalogue match identifies an offer. The shopper still needs the right blend to be selected when the product page opens. The first executable experiment tests that step for the UK Grind ten-pack.

## What happened on 18 December 2026

The offline agent used the [reassessed catalogue](catalogue-reassessment.md) and 48 frozen answers. After excluding disputed evidence, five answers supported checking House Decaf and three supported Dark Decaf. One answer supported both. Support includes recommendations that linked to the shared page. These counts measure which blends merit testing, not how often shoppers received the exact variant URL.

| Assigned destination | Reviewed SKU | In-app browser, one profile | Isolated Chromium |
| --- | --- | --- | --- |
| [House Decaf](https://grind.co.uk/products/taster-pack-pods?variant=40922412449849) | PODTRIAL-D | House | HTTP 429, selection unknown |
| [Dark Decaf](https://grind.co.uk/products/taster-pack-pods?variant=41179960999993) | PODTRIAL-E | House | Skipped after access stop |
| [Shared ten-pack](https://grind.co.uk/products/taster-pack-pods) | No target | House | Skipped after access stop |

The in-app visits retained both variant parameters. The highlighted option and tasting note showed regular House before interaction on all three pages. The same browser profile was reused and timing was uncontrolled. A saved preference or delayed initialisation could explain the result. The agent recorded these observations separately from the isolated check, which stopped on its first request. **The controlled result is inconclusive.**

Ask the merchant to reproduce both links and the shared control in fresh sessions in an approved environment. Check when the storefront reads the variant parameter and whether a later default or saved preference overrides it. If each selector works, compare returning sessions separately and trace which URL the assistant actually cited. Leave feed destinations unchanged until this is resolved. No basket, checkout, rankings or sales outcomes were tested.

## How to use the module

1. Complete a [replication](cross-platform-replication.md) and review the linked variants. Open **Platforms & sources** in that project. Under **Experiment selection**, expand **Selection and evidence** for the supporting answer IDs, SKUs and deferred tests.
2. Ask **Which experiment should we select?** The [agent skill](../gtm_lab/plugins/ai_visibility/skills/hypothesis_validation/SKILL.md) uses the read-only `select_experiment` tool. The deterministic [selector](../gtm_lab/plugins/ai_visibility/experiments/variant_probe.py) holds incomplete or incompatible studies and checks exact seller SKU, selector, blend and pack against the reviewed catalogue. It counts unique eligible answers per blend and breaks ties by explicit picks, then stable identifier. A shared control uses the last visit. Card comparisons, certification copy and occasion tests have distinct evidence requirements and stay deferred.
3. Where access is permitted and the project is ready, **Approve and run landing check** reserves one run against the current project, campaign, catalogue, assignments and browser driver. Only the fixed URLs above can be navigated. The [driver](../frontend/variant-probe.mjs) needs the local Playwright Chromium installation. It allows the assigned document and a restricted set of static assets. That restriction may affect how the page behaves.
4. Inspect the saved result or **Ask about the experiment**. Each page gets a new UK English desktop context. At three and five seconds after DOM readiness, the visible blend note and selected option must agree and stay stable. The product group, ten-pack, SKU, offer URL and retained address must also check out. Missing or conflicting evidence stays unknown. Two readings are one visit. The shared page has no intended blend.
5. A restricted response stops the remaining visits. Reopening the report or sending a duplicate approval does not repeat the run. An interrupted reservation stays unresolved. A separate operator record can be attached once via `POST /api/projects/{project}/variant-probe/observation` with the completed plan’s `basis` and ordered `rows` containing `url`, timezone-aware `at`, `button` and `label`. It never replaces an isolated visit. Original answers and the reviewed catalogue remain unchanged.

Run `make check` for the application suite and `node --test frontend/variant-probe.test.mjs frontend/landing.test.mjs` for the local browser fixtures. The fixtures use loopback pages and require no merchant traffic or model credentials.

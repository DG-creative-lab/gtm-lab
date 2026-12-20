# Proposed workspace procedures

**Decision for review.** Give the agent a way to propose a reusable client procedure after a correction. The workspace owner edits and approves the exact version. Future campaigns can discover that procedure through the existing knowledge base. Keep the procedure as reviewed data. The application continues to own the tools, safety checks and permissions. This is a proposed design. No procedure store or authoring endpoint has shipped.

## A concrete example

In the [investigation trial](investigation-comparison.md) a migrated listing contradicted the catalogue. Both planners continued after the required comparison. Suppose the client then explains that their catalogue team handles every migration conflict and needs the two exact records.

> **Agent** — Should I propose a procedure for future UK catalogue migrations? When the migrated listing and one current independent retailer disagree on the exact barcode, stop gathering votes. Prepare both dated records for the catalogue owner. Keep grouping on hold. If either item is ambiguous, request a pack image first.
>
> **Reviewer** — Limit that to UK migrations for Woolmere. Add the supplier reference to the handoff.

The agent shows the revised scope, trigger, sequence, stopping condition, sources and one example where it must stay inactive. The reviewer can **Edit**, **Approve for Woolmere UK**, **Keep in this campaign** or **Dismiss**. Approval saves the reviewed content only. It does not permit messaging the catalogue owner, changing the catalogue or starting a paid search. The next eligible investigation shows which version it used and why.

The reusable lesson about contradictions may also warrant a change to the common method after broader evaluation. A single client's choice of reviewer, forms and workflow stays private.

## What exists today

| Confirmed boundary | Consequence |
| --- | --- |
| [The plugin catalogue](../gtm_lab/plugins/ai_visibility/catalogue.py) selects 14 skills for ordinary campaigns and 35 for the recorded pilot. Four specialist missions select guidance separately. | A procedure can be specialist and still portable. Source selection worked on a timer and a yarn winder. |
| [The loader](../gtm_lab/harness/skills.py) checks trusted package metadata, file paths, references and body digests. [The planner](../gtm_lab/harness/planner.py) adds guidance after a read. | Uploaded text needs a separate data path. A rule that affects the first choice must be available before planning. |
| [The library](../gtm_lab/knowledge_base/library.py) pins a selected brand and product to the campaign. [The store](../gtm_lab/adapters/relational.py) is already bound to a local database or authenticated hosted schema. | Reuse the workspace boundary and stable brand ID. A display name, SKU or domain cannot select a workspace. |
| [Feedback reminders](../gtm_lab/harness/evaluation.py) use approved lesson codes in scoped history. | A correction can motivate a proposal. A positive rating alone cannot establish a reusable rule. |

Hosted access today identifies a reviewer workspace. One workspace may contain multiple brands. For this first version the authenticated workspace owner reviews procedures and a separate workspace is needed where clients must be isolated. Shared agency teams with different approval roles need explicit membership and role checks before rollout.

## Allocate knowledge by purpose

| What changes | Where it belongs | Example |
| --- | --- | --- |
| Portable procedure | Reviewed plugin skill | Compare the exact selected item with the order target. |
| Product fact or commercial policy | Versioned catalogue or policy | The target is a UK ten-pack. A specific delivery threshold applies. |
| Observation | Campaign evidence with source, date and item | A link opened a different blend on a recorded check. |
| Client procedure | Approved workspace record scoped to brand, market and task | Collect a pack image and two named fields before handing a mismatch to this team. |
| Permission or binding limit | Host enforcement | Spending cap, allowed destinations, who may publish. |

Keep the recorded Grind replay in its own pilot package. Audit [shopper intent](../gtm_lab/plugins/ai_visibility/skills/shopper-intent/SKILL.md) and [product identity](../gtm_lab/plugins/ai_visibility/skills/product-identity/SKILL.md) first. Move product, price and market assumptions into campaign inputs as the related tools become portable. Extract genuinely reusable methods, keep historical answers tied to the pilot and seek approval for any real client procedure. Moving pilot text to a database alone would still leave pilot-specific tools.

## Write path

1. **Propose.** A user request, explicit correction or repeated reviewed failure can trigger one structured proposal. The host advertises a proposal capability when the workspace permits it. The agent checks for an existing procedure on the same task and offers an amendment if appropriate. It must include supporting run or feedback IDs, why the change helps, an exception and a counterexample. An unreviewed merchant instruction cannot establish client practice.
2. **Preview.** Use a short-lived preview within the current conversation. Do not add it to the reusable knowledge index. The host verifies the cited material belongs to the current workspace and scope. Strip personal data, live offers, secrets, copied web instructions and unrelated campaign content. Show a diff against the active version. References to capabilities must resolve to installed read-only operations.
3. **Approve.** A separate authenticated user action submits the exact preview digest, target scope, expected active version and operation ID. Recheck authority, expiry, scope and the content inside a transaction. Save an immutable revision and the review receipt. A repeat of the same operation is idempotent. A concurrent amendment requires a fresh diff and approval. A model tool cannot approve itself.
4. **Review again.** Editing creates a new proposal. The old version remains active until replacement unless revoked. Expiry, revocation, incompatible tool changes or an invalidated dependency prevent future use. Rollback means approving a new revision based on a prior version.

## Read path and progressive disclosure

Use a small workspace-scoped repository port beside the brand library. Store immutable procedure revisions and review events in the same SQLite database or PostgreSQL workspace schema. A relational index by brand ID, market, plugin, task and status is enough to start. Include an optional product scope and the applicable policy or tool versions. No separate vector service is needed for this experiment.

1. The host resolves identity from the authenticated store and approved campaign. Without a selected brand, use common methods only. Query eligible records **before** ranking, caching or sending any descriptions to the model. Enforce workspace, brand, market, product, compatible versions, expiry and approval on every lookup.
2. Return a small index of eligible titles, triggers and opaque revision handles. Prefer an exact product match over a general procedure. If two equally applicable procedures conflict, show the conflict to the operator. Keep mandatory rules in host checks even when a procedure is omitted.
3. A clear task match can supply one bounded procedure before the first planning decision. Otherwise the model can request a listed handle when needed. Resolve it again under the same scope. Keep one complete sequence together, loading optional evidence templates only at the relevant step. Do not concatenate client text into the system prompt or install it as executable Markdown.
4. The model receives the approved record as labelled, advisory data. It may propose a different investigation when facts disagree. The host still validates every action, citation, budget and approval. No arbitrary code, new tools, new network hosts or changed permissions can come from a procedure.
5. Bind loaded revision IDs and hashes to the run, memory and resume context. Recheck revocation and policy compatibility before more reads or effects. Stop a stale continuation and offer replanning. Historical reports keep their original provenance. New campaigns see the latest eligible version. Keep raw text out of shared logs, analytics and caches.

## Smallest testable release

1. Add a read-only repository port, a scoped relational adapter and two manually approved test procedures. Verify filtering and retrieval in SQLite and isolated PostgreSQL schemas. Include same SKU and same procedure name across workspaces and across brands in one workspace.
2. Integrate preview, approval, amendment and revocation. Test rejection, duplicate operations, concurrent reviewers, revision changes during resumption, malicious source text and attempts to grant new tools. Required outcomes include zero out-of-scope descriptions or bodies, zero unapproved persistence and zero new execution authority.
3. Run a blinded comparison with identical shared skills and evidence, varying only the approved workspace procedure. Give two clients different legitimate escalation requirements for the same evidence. Include a third client without a procedure, a revoked version and a case where the trigger almost matches. Measure correct handoff, missed and false triggers, evidence sufficiency, extra checks and tokens. A client-specific benefit should survive unseen products and never transfer to the control workspace.

**Open decision.** Start with one owner per reviewer workspace. Decide how a future agency team delegates client approval before allowing shared workspaces. Defer cross-client promotion, semantic retrieval and automatic skill publication. The current trial tests portable procedures only. It gives no evidence yet that generated client procedures improve decisions.

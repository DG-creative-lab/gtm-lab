# Disposable visitor demo

Give an invited ecommerce lead five minutes to choose a UK decaf offer, inspect its evidence and propose an owner and retest rule. Use the [Grind walkthrough](grind-walkthrough.md) for the detailed operator view.

**Choose the visitor experience.** This checklist describes the disposable, shared-password pilot. For a reviewer who should resume work after a restart or another visit, use the [hosted PostgreSQL runbook](hosted-workspaces.md). The recorded evidence and commercial acceptance criteria apply to both modes. Hosted sign-out ends the session and retains the workspace.

## What the lead can do now

| Question | Evidence available in a fresh visit | Decision boundary |
| --- | --- | --- |
| Where do we drop out? | The guided walkthrough traces four historical answers through the shortlist, a conflicting destination and a counterexample. | These examples illustrate the workflow. They do not estimate market share. |
| Does the occasion matter? | **Explore shopper occasions · Recorded study** drafts a question. Send it, switch platforms and inspect round IDs, first Grind blend, winning recommendation, card warnings and choice wording. | Four pairs per platform. Morning is an unrun plan. The first Grind listing may differ from the winner. |
| What should we try? | Inspect the buying link, change the hypothetical URL, challenge the agent and download the guided case brief. | Ask engineering to verify the selected SKU on staging with clean and returning profiles. Obtain the merchant export. Hold on unresolved identity and stop on a wrong SKU or lost preference. |
| Can I try my own idea? | Use the offline analyst and temporary project planning with public or fictional inputs. | Recorded results belong to the Grind example. Fresh projects need their own evidence. No background collection, personal model keys, merchant changes or live shopper searches. |

The four guided examples, the original 24-slot queue, the separate 48-response compostability study and the 48-response occasion study have different purposes. The visitor receives a [compact occasion replay](../data/pilots/grind-occasions.json) alongside the guided example. It never populates campaign slots. The full research database stays local.

## Reading the occasion study

Each platform has four neutral and four after-dinner answers for a compatible machine. The other 24 answers are machine controls across the three platforms. Review the controls before interpreting the 12 eligible pairs. All shoppers keep home composting, UK market, a Nespresso Original, a one-off ten-pack and a price under £6 before delivery fixed in the eligible comparison.

| Platform | Grind top three, neutral → dinner | Grind picked, neutral → dinner | What to test next |
| --- | --- | --- | --- |
| ChatGPT Search | 0/4 → 3/4 | 0/4 → 0/4 | Torrié won all eight. Certification appeared near six choices. Verify the exact pack's certification before testing how clearly it is displayed. |
| Meta Muse | 4/4 → 4/4 | 1/4 → 3/4 | The first Grind blend shifted from House Decaf to Dark Decaf in all four pairs. Torrié won the last dinner round. Repeat across days before prioritising Dark for evenings. |
| Google AI Mode | 4/4 → 4/4 | 4/4 → 4/4 | Check that the selected destination serves the recommended blend. This sample leaves no room to raise the pick count. |

The [analysis](../gtm_lab/plugins/ai_visibility/experiments/occasions.py) reads reviewed recommendations, preserves unresolved identities and checks the frozen study before scoring. The replay retains the questions, slot IDs and derived outcomes for the 24 eligible answers. Its content is checked against the reviewed file digest before the recorded report is shown; this detects changes to the packaged file but is not an independent audit of the study. It cannot re-audit the original controls or raw wording. English phrase matching around an explicit pick can miss paraphrases or misread context. Treat attributes as leads for manual review. They establish neither product facts nor a platform's ranking mechanism.

The optional morning test has six proposed question orders. Freeze the endpoint, conditions, dates, controls and review rules **before** collecting new evidence. Keep new measurements separate from this exploratory study. The demo makes no claim about incremental sales.

## Building a visitor package

Build the visitor package from the reviewed commit. The bundled evidence supports the recorded study without an operator’s research database.

From a clean checkout with the frontend browser test dependencies installed, run the following commands.

```sh
make setup
make check smoke pilot-bundle
git rev-parse HEAD
shasum -a 256 .local/gtm-lab-pilot.tar.gz
```

Record the commit and digest together. The build tests an extracted copy before replacing the archive. The visitor UI omits the evaluation dashboard and unrelated snapshot exports. Two saved evaluation inputs support the guided case. The regression scorer and browser drivers are included because replay verification reads their bytes. The package omits the study harnesses, development environment, owner database and credentials.

Transfer only the tested archive. Check its digest, extract into an empty directory and run `uv sync --locked --no-dev --python 3.14` there. Set a new `GTM_DEMO_PASSWORD` in the host secret store and use the pilot command below from that directory. For semantic procedure matching in the isolated archive, run `.venv/bin/python -m scripts.setup_minilm` after extraction and dependency setup. The archive omits the weights. Without them, chat uses the keyword fallback. The running demo works offline.

## Release checklist

Finish rows 1 and 2 before hosting. Row 3 creates a private staging URL. Complete row 4 before handing it to the intended tester. Row 5 is the test itself.

| Step | Owner | Remaining work and acceptance check |
| --- | --- | --- |
| 1 · Review the integrated candidate | Engineering | Check the proposed changes against current main, run CI and reproduce the visitor package from the reviewed commit. |
| 2 · Clear the demo contents | Product + engineering | Inspect everything a visitor receives, including the seed, API payloads, downloadable brief, DEPT® mark and links. Approve or replace examples and branding. Exclude personal research files, unrelated exports and secrets from the deployment package. Verify that opening a source is clearly an external navigation. |
| 3 · Host one protected instance | Engineering | Choose an HTTPS host for one long-running Python process. Build with the lockfiles, inject a new secret, set the exact origin and a memory, storage and cost limit. Block direct public backend access. Configure the proxy checks below and record a rollback revision. |
| 4 · Test the deployed URL | Engineering + independent reviewer | Run the access matrix below on HTTPS and repeat the journey on desktop and a narrow phone. Verify a clean reload, an expired visit, keyboard navigation, a completed offline chat, export and reset. Fix blockers. Rehearse once without coaching, check the presentation and walkthrough and keep an offline fallback. |
| 5 · Invite and observe | Demo owner | Give the invited tester the URL and secret separately, explain session reset and ask them to use public examples only. Capture time, wrong turns and what they think was measured. Stop the instance or rotate the secret and restart after the trial. |

**Release criterion** — A new visitor can identify where Grind loses a choice, point to a contrary round, explain why the evidence is limited and name a reversible test and its stop rule in five minutes. Hold the release if a visitor can see someone else's work, initiate spend, reach the operator server, or mistake a simulation for a live result.

## Running the protected demo

After `make setup`, supply a random `GTM_DEMO_PASSWORD` through the environment. Use a password manager or secret store. For a local zsh rehearsal, enter it at the hidden prompt.

```sh
read -rs 'GTM_DEMO_PASSWORD?Demo password: '
GTM_DEMO_PASSWORD="$GTM_DEMO_PASSWORD" make pilot
unset GTM_DEMO_PASSWORD
```

Open [the private rehearsal](http://127.0.0.1:8780/). Use the exact hostname. The launcher rejects a missing password or one outside its length and variety checks. Use a generated secret of at least 24 random characters. Keep the operator commands `make demo` and `make run` on the owner's machine.

For an HTTPS reverse proxy, substitute the actual hostname in this example. The sample bind is only for a private service network behind the proxy. Use the default loopback bind for a proxy on the same host.

```sh
.venv/bin/python -m gtm_lab pilot --host 0.0.0.0 --port 8780 --origin https://demo.example.org
```

- Use a dedicated hostname and serve the whole site through the gate. Terminate TLS at the proxy, preserve the public Host and Origin, disable shared caching and response buffering for chat, and cap request sizes and rates. Keep credentials, cookies, prompts and response bodies out of logs. Use `GET /login` for health checks with the expected host.
- Each login receives a separate temporary SQLite workspace and a random, server-tracked cookie. HTTPS sets Secure, HttpOnly and SameSite Strict. Sessions expire two hours after login. Sign-out revokes access and discards the workspace after active requests finish. Use disposable temporary storage and clear it on replacement, including after crashes. Local downloads remain on the tester's device. See [OWASP session management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
- One shared secret allows up to 12 concurrent visits. Ten failed attempts in a rolling minute temporarily block all logins. Add per-client throttling at the proxy to limit disruption. See [OWASP authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html). A process restart ends all visits. To revoke a shared invitation, rotate the secret and restart. There is no per-person revocation or durable visitor history.
- Deploy one process, with no owner database, model credentials or merchant credentials. Keep direct runtime egress disabled for this replay. If a release fails, take the URL offline or restore the last tested protected build, rotate the password and repeat the checks. Never fall back to the operator service.

### Hosted access checks

| Check | Expected |
| --- | --- |
| Signed out, guessed project URL, direct static file or API | Root leads to sign-in. App files and data are unavailable. Wrong passwords fail. |
| Two separate browser profiles | A chat in one profile is inaccessible in the other even with its exact URL. Refresh preserves only the current visit. |
| Signed in | The guided view and occasions load. Saved evaluation exports, live discovery, external models and personal connections remain unavailable. |
| Wrong write origin or host, expired or revoked session | The request fails. Returning to the root after sign-out requires a new login. |
| Restart or rollback | Previous cookies fail. The replacement starts with a clean case and the correct secret. |

## Five-minute rehearsal

For a five-page handout, cover the ecommerce decision, the route from question to offer, a recorded recommendation and destination, the alternatives considered, then the owner and retest rule. Include the option to wait when evidence is missing.

Spend 30 seconds on the brief, 60 on one real answer, 60 tracing its product link, 60 challenging the explanation with a control, 60 on the action and retest and 30 on what the lead can inspect next. Keep the agent trace available for questions.

## After the demo

Prioritise issues observed in the trial. For returning reviewers switch to [hosted workspaces](hosted-workspaces.md). Before using confidential client data, establish team membership, permissions, retention and deletion, an audit trail and isolation tests appropriate to that deployment.

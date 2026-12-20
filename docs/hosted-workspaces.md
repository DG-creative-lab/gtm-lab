# Invite-only workspaces on PostgreSQL

The hosted app opens the recorded Grind case with the offline analyst selected. Reviewers can opt into live analysis using their own provider accounts. Each access code opens one reviewer's saved projects, chat history and evidence. Use a separate code for every person. A code is a reusable credential, so anyone who obtains it can return to that workspace. There is no public sign-up, email recovery or administrative browser endpoint.

## Choose the mode

| Start command | Identity and state |
| --- | --- |
| `make demo` | Local operator with a persistent SQLite file under `.local/`. Keep this service on loopback. |
| `make pilot` | Shared password, disposable SQLite workspace per visit. Restart, expiry or sign-out ends the visit. |
| `python -m gtm_lab hosted serve` | Personal code, PostgreSQL-backed session and saved workspace. Signing out revokes the current session. Another login with that code restores the workspace. |

The PostgreSQL path is for a small invited group using public or fictional material. Each new reviewer gets the same bundled Grind example with empty personal history. The application never imports an operator's SQLite file. The operator’s model credentials, automated collection, merchant changes and operator evaluation exports remain unavailable. A saved research checkpoint can survive a restart. This does not enable unattended research while the service sleeps.

## Connect a model

Sign in with a personal access code. Select **Analyst model** in the sidebar or **Choose analyst model** in chat. A provider connection is optional and separate from workspace access.

- **Offline** runs the saved evidence tools for free. The shared-password pilot always uses this mode.
- **OpenRouter** opens the [OpenRouter approval screen](https://openrouter.ai/docs/guides/overview/auth/oauth). Choose the account and check the spending limit and expiry. GTM Lab suggests $1 and one hour. The reviewer can change both. No password or API key needs to be copied into GTM Lab. Allow pop-ups for the site. If the window closes before approval, cancel in the dialog and try again.
- **OpenAI** accepts a reviewer’s API key in the password field. The tab sends it in the Authorization header on each live turn. The provider checks the key on the first request. Never paste credentials in a chat or brief.

Connecting alone sends no shopper prompt. A live turn can make up to five paid model requests and four tool calls. The [model input](architecture.md#what-a-live-model-receives) can include the question, campaign materials, product policy, one matched procedure, tool results and up to four recent turns. OpenRouter routes to OpenAI. Use only public or fictional inputs. The chat saves the answer, tool results and any displayed reasoning summary. The request count is a per-turn limit. Set a spending limit with the provider. Live analysis covers saved evidence in project chat, the guided case, platform reviews and objective planning. It cannot initiate new shopper searches or merchant visits.

Use **Shopper platforms** to see which services supplied the recorded answers and which project observations still need review. Choosing an analyst changes who interprets that evidence.

Live analyst chat requests a server-sent event stream over POST. Once an evidence tool has returned, the browser shows provisional text as it arrives. A new tool call clears the draft. Only a completed answer appears as commentary in saved history. Reload the chat after an interruption to check whether the server finished. Keep response buffering disabled on the chat route. Clients that omit `Accept: text/event-stream` still receive newline-delimited JSON.

**Campaign evidence** in the project brief has its own paid action. Connect with the OpenRouter popup and approve an unbranded shopper question. The server sends only the question and fixed instructions to OpenRouter using the configured OpenAI model and the [web search tool](https://openrouter.ai/docs/guides/features/server-tools/web-search) with Exa. The limit is one tool use and five results. The app saves the returned answer, model, time, provider citations and review status in the project. It never signs in to consumer platforms. Only accepted results enter analysis. The names of brands in an answer and the order of search citations cannot establish an organic rank.

An in-progress request reserves that shopper question. A failed request or an interrupted reservation older than three minutes requires an explicit retry. Check provider activity first because a previous attempt may already have used credits. Hosted reviewers can also record redacted consumer answers themselves and run local wording checks. The disposable password pilot stays offline.

After accepting a web result, a reviewer can separately approve [an offer investigation](evidence-investigation.md). This sends the approved question, public brand, item, market, answer and public listing excerpts through OpenRouter. The maximum is two paid model requests, one Exa search and eight direct public listing reads. Direct merchant reads originate from the app server. Merchant pages may differ by location or block access. The offline analyst can discuss the saved investigation after disconnection.

If a paid turn ends before its result is saved, a new paid turn in that chat requires confirmation. Check the previous result and provider usage before sending again, or switch to Offline.

**Connection lifetime.** OpenRouter uses S256 PKCE. The popup returns a short-lived code to the initiating tab. Only that tab can present the pending ticket and matching state through the signed-in page. The server exchanges the code and keeps the resulting key in process memory. The tab receives an opaque handle bound to that login. A pending ticket expires after ten minutes and a connected handle after one hour at most. Keep one app process. A server restart drops OpenRouter connections and leaves saved workspaces intact.

Disconnect, reload or sign out to return to Offline. Closing a tab requests cleanup on a best-effort basis. An interrupted connection may remain in server memory until expiry. Disconnecting does not cancel an in-flight request or revoke a key at the provider. Use OpenRouter’s key settings to revoke a grant. No provider keys or connection handles belong in PostgreSQL or browser storage.

**Deployment check.** Use the exact HTTPS origin and preserve the callback path `/openrouter/callback/<channel>` and query parameters. The public callback page only relays a code to the tab. It cannot access workspace data. Keep callback queries, Authorization, X-GTM-Connection, X-GTM-Page, cookies and request bodies out of logs. Permit outbound HTTPS to `openrouter.ai` and `api.openai.com`. No shared service key is required. Rehearse approval, denial, a guided answer and sign-out with a test account before inviting reviewers. The automated suite simulates provider traffic.

## Set up Neon

1. Create a dedicated [Neon project](https://neon.com/pricing) near the service region. The supplied [Render Blueprint](../render.yaml) uses Frankfurt. Keep test and production databases separate. Use a role dedicated to this app with permission to create schemas in its database. No superuser privileges are needed.
2. Use a PostgreSQL connection URL with the database name and TLS. A pooled Neon endpoint is suitable. Only transaction-scoped locks and settings are used. The driver upgrades remote `sslmode=require` to `verify-full` with system roots by default. Preserve the connection's channel binding setting. See [Neon TLS](https://neon.com/docs/connect/connect-securely) and [connection pooling](https://neon.com/docs/connect/connection-pooling).
3. Store the URL in the host's secret settings as `GTM_DATABASE_URL`. Keep it out of the repository, browser bundle, tickets and chat. For administration on your Mac, use a trusted shell. The following zsh prompt hides input and avoids placing the URL in shell history.

```sh
uv sync --locked --python 3.14 --extra hosted
read -rs 'GTM_DATABASE_URL?Neon connection URL: '
export GTM_DATABASE_URL
.venv/bin/python -m gtm_lab hosted migrate
.venv/bin/python -m gtm_lab hosted invite reviewer-01
unset GTM_DATABASE_URL
```

An invitation prints a random 256-bit code once. Use a private terminal, store the result in a password manager and deliver it separately from the URL. Choose pseudonymous aliases. Create a different account for rehearsals. Reuse the same database for redeploys.

## Operate the service

Create the free web service from the reviewed branch using the Blueprint. Automatic deploys are turned off. Set the secret when prompted. The [native build](../scripts/build_hosted.sh) installs locked dependencies, verifies the extracted visitor package and copies the [verified MiniLM files](workspace-procedures.md#model-setup) outside the served frontend. The build needs curl and HTTPS access to the pinned assets. Matching runs locally on the server. It publishes a fresh directory under `.local/hosted`. Run the app from that directory to keep the operator UI and unrelated exports outside the served tree.

| Render setting | Value |
| --- | --- |
| Build | `bash scripts/build_hosted.sh` |
| Start | `cd .local/hosted && exec ../../.venv/bin/python -m gtm_lab hosted serve --host 0.0.0.0` |
| Health check | `/login` |
| Origin | Defaults to [RENDER_EXTERNAL_URL](https://render.com/docs/environment-variables). For a dedicated custom domain set `GTM_ORIGIN` to the exact HTTPS origin, without a trailing slash. Preserve the Host and Origin headers. |
| Port | The launcher reads `PORT`. Keep the backend behind the HTTPS proxy. |

The personal-code service does not use `GTM_DEMO_PASSWORD`. Do not set operator model credentials on the host. Keep request bodies, cookies and connection details out of logs. Use per-client rate limits and request size limits at the edge where available. Ten failed logins in a rolling minute temporarily block all sign-ins. This small pilot has a shared throttle. A verified session lasts two hours from sign-in. If it expires, reopen the app and use the same code.

[Render Free](https://render.com/docs/free) can take about a minute to resume after 15 minutes without inbound traffic. The database may also need to wake up. Open the sign-in page and run a rehearsal shortly before a scheduled demonstration. For an asynchronous review, include a first-load note and a screenshot in the invitation. A sleeping service retains committed results in Neon. An interrupted turn may need review. Unsaved drafts can be lost. Do not promise instant availability.

Before sending the URL, use two separate browser profiles. Confirm that the same code restores a saved chat after sign-out and after a restart, a different code cannot open that URL, expiry requires sign-in and the guided report and export work. Verify the actual HTTPS cookie, proxy and cold start. Keep a local fallback for the walkthrough.

## Access lifecycle

Run these commands from a trusted workstation with the database secret set as above. Substitute the intended alias.

| Action | Effect |
| --- | --- |
| `hosted rotate reviewer-01` | Prints a replacement code and revokes existing sessions. Retains data and can reactivate a revoked alias. |
| `hosted revoke reviewer-01` | Invalidates the code and all sessions. Keeps the workspace for controlled recovery. |
| `hosted purge reviewer-01` | Requires prior revocation. Permanently drops that workspace and its account from the active database. |

Prefix the action with `.venv/bin/python -m gtm_lab`. Revocation takes effect on subsequent requests. Previously downloaded files and content already displayed remain with the reviewer. Decide a retention period before inviting anyone. After that period revoke and purge the alias. Provider backups follow the provider's own retention settings.

## Storage and tests

- [Access](../gtm_lab/workspace/access.py) migrates the account and session tables under a transaction lock. Each invite creates a randomly named PostgreSQL schema in the same transaction. The database stores hashes of the high-entropy codes and cookies. No workspace identifier supplied by a browser selects the schema.
- [The PostgreSQL adapter](../gtm_lab/adapters/postgres.py) sets a transaction-local search path using the authenticated UUID. The pool resets this context at transaction end. Guarded changes use a workspace lock. Chat operations acquire a separate transaction lock per workspace and chat. Application credentials have privileges across these schemas, so the server and database role remain trusted. This is for invited reviewers, with no shared team memberships or enterprise isolation guarantees.
- [Shared queries](../gtm_lab/adapters/relational.py) retain evidence guards and operation identities. PostgreSQL adds explicit row ordering, functions for JSON and slot lookups and generated keys. Version 1 provisions new schemas. Future schema changes must migrate existing workspaces, including revoked accounts, before advancing the migration version.
- To run the integration suite, set `GTM_TEST_DATABASE_URL` to a dedicated disposable loopback PostgreSQL database with a name ending in `_test`. Never set this to a hosted workspace. Run `bash scripts/build_hosted.sh`, then `(cd frontend && npx playwright-core install chromium)`, `make check-frontend` and `make check-hosted`. The latter runs the database cases and restarts a local server in a Chromium journey using temporary reviewer accounts. The database tests skip during regular SQLite development when the variable is absent.

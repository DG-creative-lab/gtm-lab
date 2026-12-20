// The Python test controls a local disposable PostgreSQL database and the app process.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { createInterface } from "node:readline";
const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const { base, codes } = JSON.parse((await lines.next()).value);
const browser = await chromium.launch();
try {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await context.route("**/*", (route) => {
    if (
      route
        .request()
        .url()
        .startsWith(base + "/")
    )
      return route.continue();
    errors.push("External request");
    return route.abort();
  });
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  const login = async (code, tab = page) => {
    await tab.getByLabel("Personal access code").fill(code);
    await tab.getByRole("button", { name: "Sign in", exact: true }).click();
    await tab.locator(".lead h1").waitFor();
    await tab.getByText(/Private workspace · Saved/).waitFor();
  };
  await page.goto(base);
  await login(codes[0]);
  async function exerciseConnections() {
    let approvals = 0;
    await context.route("https://openrouter.ai/auth?*", async (route) => {
      const params = new URL(route.request().url()).searchParams;
      assert.equal(params.get("code_challenge_method"), "S256");
      const target = new URL(params.get("callback_url"));
      assert.equal(target.origin, base);
      assert(target.pathname.startsWith("/openrouter/callback/"));
      if (approvals++ === 0) target.searchParams.set("error", "access_denied");
      else {
        target.searchParams.set("state", params.get("state"));
        target.searchParams.set("code", "approved");
      }
      await route.fulfill({
        contentType: "text/html",
        body: `<script>location.replace(${JSON.stringify(target.href)})</script>`,
      });
    });
    const chooser = page.getByRole("dialog", { name: "Choose analyst model" });
    const select = (name) =>
      chooser.locator("button.choice").filter({ hasText: name }).click();
    const model = page.getByRole("button", {
      name: "Choose analyst model",
      exact: true,
    });
    const message = page.getByLabel("Message", { exact: true });
    const savedHistory = async () => {
      await page.waitForFunction(
        () => !document.querySelector("button.model")?.disabled,
      );
      const thread = new URL(page.url()).searchParams.get("chat");
      return page.evaluate(async (thread) => {
        const r = await fetch("/api/workspace?thread=" + thread, {
          headers: {
            "X-GTM-Page": document.querySelector('meta[name="gtm-page"]')
              .content,
          },
        });
        return (await r.json()).history;
      }, thread);
    };
    const send = async (provider) => {
      const result = page.waitForResponse(
        (r) =>
          r.request().method() === "POST" &&
          r.url().includes("/chats/") &&
          r.request().postDataJSON().route === provider,
      );
      await click("Send message");
      const response = await result;
      assert.equal(response.status(), 200);
      assert.match(response.headers()["content-type"], /text\/event-stream/);
      const headers = await response.request().allHeaders();
      assert.equal(
        Boolean(headers["x-gtm-connection"]),
        provider === "openrouter",
      );
      assert.equal(Boolean(headers.authorization), provider === "openai");
      assert(!JSON.stringify(headers).includes("sk-or-v1-"));
      assert(!response.request().postData().includes("sk-"));
      const preview = page.locator(".answerPreview");
      await preview.filter({ hasText: /^The saved buy link$/ }).waitFor();
      assert(await model.isDisabled());
      const history = await savedHistory();
      assert.equal(await preview.count(), 0);
      const article = page.locator("article").last();
      const warning = article.locator(".decisionWarning");
      if (provider === "openai") {
        await warning.getByText(/Stop if the proposed Decaf link/).waitFor();
        assert.match(
          await warning.innerText(),
          /shared link alone must not stop/,
        );
      } else {
        assert.equal(await warning.count(), 0);
        await article.getByText("Hold the listing edit").waitFor();
      }
      await article.getByText(/^Advance to human review only if/).waitFor();
      const interpretation = article.getByText(
        "Model explanation · Unverified",
        {
          exact: true,
        },
      );
      const modelText = article.getByText(
        /The saved buy link pointed to regular House/,
      );
      assert.equal(await modelText.isVisible(), false);
      await interpretation.click();
      await modelText.waitFor();
      assert.doesNotMatch(
        await article.innerText(),
        /publish_now|shared_only_misses_once/,
      );
      assert(
        history.some(
          (r) =>
            r.result?.route === provider &&
            r.result?.status === "complete" &&
            r.result.commentary.startsWith(
              "The saved buy link pointed to regular House.",
            ) &&
            (provider === "openrouter"
              ? r.result.events[0].tool === "case_decision" &&
                r.result.decision.shared_only_misses_once === "human_review" &&
                r.result.evaluation.output.state === "screened"
              : r.result.events[0].tool === "case_destination"),
        ),
      );
      assert(!JSON.stringify(history).includes("sk-or-v1-"));
      assert(!JSON.stringify(history).includes("sk-" + "a".repeat(32)));
      const stored =
        JSON.stringify(await context.storageState({ indexedDB: true })) +
        (await page.evaluate(() => JSON.stringify(sessionStorage)));
      assert(
        !stored.includes(headers["x-gtm-connection"] || "sk-" + "a".repeat(32)),
      );
    };
    await click("Analyst model");
    await select("OpenRouter");
    assert.equal(await chooser.locator("input[type=password]").count(), 0);
    await click("Connect OpenRouter");
    await chooser.getByText(/Approval cancelled/).waitFor();
    await click("Connect OpenRouter");
    await chooser.waitFor({ state: "hidden" });
    await click("Ask about the guided case");
    assert.equal(await model.innerText(), "OpenRouter");
    await message.fill(
      "What should the ecommerce lead test before changing the feed?",
    );
    await send("openrouter");
    await click("Choose analyst model");
    const discard = page.waitForResponse(base + "/api/openrouter/disconnect");
    await click("Disconnect OpenRouter");
    assert.equal((await discard).status(), 200);
    assert.equal(await model.innerText(), "Offline");
    await click("Choose analyst model");
    await select("OpenAI · BYOK");
    const key = chooser.getByLabel("Session API key");
    await key.fill("sk-or-v1-" + "b".repeat(64));
    assert(
      await chooser
        .getByRole("button", { name: "Use OpenAI · BYOK" })
        .isDisabled(),
    );
    await key.fill("sk-" + "a".repeat(32));
    await click("Use OpenAI · BYOK");
    await message.fill("Which link opened House?");
    await send("openai");
    const draft = "Check that link again.";
    const attempts = [];
    const draftRequest = (request) =>
      request.method() === "POST" &&
      request.url().includes("/chats/") &&
      request.postDataJSON().text === draft;
    const track = (request) => {
      if (draftRequest(request)) attempts.push(request);
    };
    const attempt = async (label) => {
      const response = page.waitForResponse((r) => draftRequest(r.request()));
      await click(label);
      return response;
    };
    page.on("request", track);
    await message.fill(draft);
    const interrupted = await attempt("Send message");
    await page.getByText(/Unable to confirm completion/).waitFor();
    assert.equal(await page.locator(".answerPreview").count(), 0);
    const recovered = await attempt("Send message");
    assert.equal(recovered.url(), interrupted.url());
    const confirm = "Confirm new paid turn";
    await page.getByRole("button", { name: confirm, exact: true }).waitFor();
    page.once("dialog", (dialog) => dialog.dismiss());
    await click(confirm);
    assert.equal(attempts.length, 2);
    page.once("dialog", (dialog) => dialog.accept());
    const completed = await attempt(confirm);
    assert.notEqual(completed.url(), interrupted.url());
    assert.equal(completed.request().postDataJSON().confirm_new_paid, true);
    const operation = new URL(completed.url()).pathname.split("/").at(-1);
    assert.equal(
      (await savedHistory()).find((run) => run.id === operation)?.result
        ?.status,
      "complete",
    );
    page.off("request", track);
    await page.reload();
    await model.waitFor();
    assert.equal(await model.innerText(), "Offline");
    const savedDecision = page
      .locator("article")
      .filter({ hasText: "Hold the listing edit" })
      .first();
    await savedDecision.getByText(/^Advance to human review only if/).waitFor();
    assert.equal(await savedDecision.locator(".decisionWarning").count(), 0);
    assert.equal(
      await savedDecision
        .getByText(/The saved buy link pointed to regular House/)
        .isVisible(),
      false,
    );
    await page.goto(base + "/?new=1");
    await page.locator("header .breadcrumb").click();
    await page
      .getByRole("dialog", { name: "Projects" })
      .getByRole("button", { name: "New project", exact: true })
      .click();
    await click("Manage library");
    await click("Add brand");
    for (const [label, value] of [
      ["Brand name", "Field"],
      ["Market", "Ireland"],
      ["Brand profile", "Optics for wildlife enthusiasts"],
      ["Commercial policy", "policy-marker-541"],
      ["Product or variant", "Field binoculars"],
      ["Catalogue ID or SKU", "F1"],
      ["Product facts", "8x magnification"],
    ]) {
      await page.getByLabel(label, { exact: true }).fill(value);
    }
    await click("+ Add research source");
    await page.getByLabel("Source label").fill("Product guide");
    await page
      .getByLabel("Public HTTPS page")
      .fill("https://example.org/field");
    await click("Approve & save");
    await page.getByText("Field · Version 1 approved.").waitFor();
    await click("Back");
    await page
      .getByLabel("Campaign brief or question")
      .fill(
        "Brand: Field\nAudience: Birders\nGoal: Test discovery\nPlatforms: ChatGPT Search, Meta Muse, Google AI Mode",
      );
    await page.getByText("Client notes · Optional").click();
    await page
      .getByLabel("Client notes", { exact: true })
      .fill(
        "Brand: Field\nProduct: Field binoculars\nMarket: Ireland\nBehaviour: low weight\nInternal: marker-540\nPlatforms: Dots",
      );
    await click("Review scope");
    const suggestions = page.getByText(/Suggested by Client notes/);
    await suggestions.first().waitFor();
    assert.equal(await suggestions.count(), 3);
    const brand = page.getByLabel(/Which brand are we studying/);
    const market = page.getByLabel(/Which market/);
    const item = page.getByLabel(/Which product or range/);
    const behaviour = page.getByLabel(/How do they shop or decide/);
    const shopperQuestion = page.getByLabel(/First shopper question/);
    await click("Suggest a shopper question");
    assert.match(await shopperQuestion.inputValue(), /Ireland.*low weight/);
    await market.fill("Norway");
    assert.equal(await shopperQuestion.inputValue(), "");
    await click("Suggest a shopper question");
    await shopperQuestion.fill("Which binoculars suit travellers?");
    assert.equal(await suggestions.count(), 2);
    await brand.fill("Orion");
    await click("Preview plan");
    await page.getByText(/differs on brand, market/).waitFor();
    assert.equal(await item.inputValue(), "");
    assert.equal(await behaviour.inputValue(), "");
    assert.equal(await market.inputValue(), "Norway");
    assert.equal(
      await shopperQuestion.inputValue(),
      "Which binoculars suit travellers?",
    );
    assert.equal(
      await page.getByLabel(/Who would benefit/).inputValue(),
      "Birders",
    );
    assert.equal(
      await page
        .getByRole("button", { name: "Approve & create project" })
        .count(),
      0,
    );
    await brand.fill("Field");
    await market.fill("Ireland");
    await item.fill("Field binoculars");
    await behaviour.fill("low weight");
    await shopperQuestion.fill("");
    await click("Suggest a shopper question");
    const question = await page
      .getByLabel(/First shopper question/)
      .inputValue();
    assert(question.includes("binoculars") && !question.includes("Field"));
    await click("Preview plan");
    await click("Edit scope");
    await click("Back to brief");
    await page.getByLabel("Saved brand").selectOption({ index: 1 });
    await page.getByLabel("Catalogue product").selectOption("F1");
    await page.getByText("Client notes · Optional").click();
    await page
      .getByLabel("Client notes", { exact: true })
      .fill("Behaviour: low weight\nInternal: marker-540\nPlatforms: Dots");
    const clarifyUrl = base + "/api/planning/clarify";
    let resumeClarification;
    const holdClarification = new Promise((resolve) => {
      resumeClarification = resolve;
    });
    await page.route(
      clarifyUrl,
      async (route) => {
        await holdClarification;
        await route.continue();
      },
      { times: 1 },
    );
    const clarification = page.waitForRequest(clarifyUrl);
    await click("Review scope");
    const selection = (await clarification).postDataJSON().selection;
    try {
      assert.equal(selection.sku, "F1");
      for (const control of [
        page.getByLabel("Saved brand"),
        page.getByLabel("Catalogue product"),
        page.getByRole("button", { name: "Clear selection" }),
        page.getByRole("button", { name: "Manage library" }),
      ]) {
        assert(await control.isDisabled());
      }
    } finally {
      resumeClarification();
    }
    await page
      .getByText(/Suggested by Field/)
      .first()
      .waitFor();
    assert.equal(await page.getByText(/Suggested by Field/).count(), 2);
    assert.equal(await suggestions.count(), 1);
    await click("Suggest a shopper question");
    assert.equal(await shopperQuestion.inputValue(), question);
    const pinnedPreview = page.waitForRequest(base + "/api/planning/preview");
    await click("Preview plan");
    assert.deepEqual(
      (await pinnedPreview).postDataJSON().intake.selection,
      selection,
    );
    const pinnedApproval = page.waitForRequest(base + "/api/planning/approve");
    await click("Approve & create project");
    assert.deepEqual(
      (await pinnedApproval).postDataJSON().intake.selection,
      selection,
    );
    await click("Set up OpenRouter");
    await select("OpenRouter");
    await click("Connect OpenRouter");
    await click("Run one paid search");
    await page
      .getByText("See the retailer for details.", { exact: true })
      .waitFor();
    await page.getByText(/1 search ·/).waitFor();
    await click("Accept for analysis");
    await page
      .getByText(/0 platform answers · 1 accepted web result/)
      .waitFor();
    await click("Run paid investigation");
    const study = page.getByRole("region", { name: "Offer investigation" });
    await study.getByText("A hypothesis to test").waitFor();
    await page.reload();
    await study.getByText("A hypothesis to test").waitFor();
    await study.getByText("Weight is listed.").waitFor();
    assert.equal(
      await study
        .getByRole("button", { name: "Run paid investigation" })
        .count(),
      0,
    );
    await click("Observed answer");
    assert.equal(
      await page.getByLabel("Planned observation").locator("option").count(),
      3,
    );
    await click("Discuss findings");
    await page.reload();
    await message.waitFor();
    assert.match(await message.inputValue(), /Inspect the campaign evidence/);
    assert.equal(await model.innerText(), "Offline");
    await click("Send message");
    await page
      .locator("p.response")
      .filter({ hasText: /Field appeared by name in 0 of 1/ })
      .waitFor();
    await page
      .locator("p.response")
      .filter({ hasText: /Listing specifications influence inclusion/ })
      .waitFor();
    await click("Clear question");
    await click("Draft procedure");
    assert.match(await message.inputValue(), /Draft a procedure/);
    await message.fill(
      "Draft a procedure: For a barcode mismatch ask the Field desk to verify the carton.",
    );
    await click("Send message");
    await click("Review draft");
    await page.getByLabel("Procedure name").fill("Field desk check");
    await page.getByLabel(/Responsible team/).fill("Field operations");
    await page
      .getByLabel("Exception", { exact: true })
      .fill("Exclude wholesale buyers.");
    const procedureScope = page.getByRole("combobox", { name: /^Applies to/ });
    const pinnedSku = await procedureScope.inputValue();
    assert(pinnedSku);
    await procedureScope.selectOption("");
    const previewUrl = base + "/api/knowledge/procedures/preview";
    let releasePreview;
    const heldPreview = new Promise((resolve) => {
      releasePreview = resolve;
    });
    await page.route(
      previewUrl,
      async (route) => {
        await heldPreview;
        await route.continue();
      },
      { times: 1 },
    );
    const previewRequest = page.waitForRequest(previewUrl);
    await click("Preview procedure");
    try {
      assert.equal((await previewRequest).postDataJSON().sku, null);
      assert(await procedureScope.isDisabled());
      assert(await page.getByLabel("Procedure name").isDisabled());
    } finally {
      releasePreview();
    }
    await page
      .getByText("Product identity · All products · Revision 1", {
        exact: true,
      })
      .waitFor();
    await click("Edit");
    await procedureScope.selectOption(pinnedSku);
    await click("Preview procedure");
    await click("Approve procedure");
    await page.getByText(/Approved · Revision 1/).waitFor();
    await page.reload();
    await message.fill("Are these two listings the same item?");
    await click("Send message");
    const guidance = page.getByText(/Operator checklist/).first();
    await guidance.waitFor();
    await page
      .getByText(/Responsible team · Field operations/)
      .first()
      .waitFor();
    await page.getByText(/Matched by meaning/).waitFor();
    await page.getByText("Review steps · offline mode").first().click();
    assert.match(
      await page.locator("article").last().innerText(),
      /Field desk/,
    );
    await message.fill(
      "Check the barcode. This order is for a wholesale buyer.",
    );
    await click("Send message");
    await page.getByText(/This looks like an exception/).waitFor();
    assert.equal(await page.getByText(/Operator checklist/).count(), 1);
    await message.fill(
      "Draft a procedure: Check the price with the retail desk.",
    );
    await click("Send message");
    await page.getByRole("button", { name: "Review draft" }).nth(1).click();
    assert.equal(
      await page.getByRole("combobox", { name: /^Task/ }).inputValue(),
      "offers",
    );
    await page.getByLabel("Procedure name").fill("Retail desk check");
    await click("Preview procedure");
    await click("Approve procedure");
    await page
      .getByText(/Approved · Revision 1/)
      .last()
      .waitFor();
    await page.reload();
    const combined = "Check the barcode and the price.";
    await message.fill(combined);
    await click("Send message");
    await page.getByText(/Several approved procedures/).waitFor();
    await click("Retail desk check · offers · v1");
    assert.equal(await message.inputValue(), combined);
    await click("Clear procedure");
    await message.fill("");
    await click("Field desk check · identity · v1");
    const selectedTurn = (request) =>
      request.method() === "POST" &&
      request.url().includes("/chats/") &&
      request.postDataJSON()?.text === combined;
    const interrupt = (route) =>
      selectedTurn(route.request()) ? route.abort() : route.fallback();
    const chatCalls = "**/api/projects/*/chats/*/*";
    await page.route(chatCalls, interrupt, { times: 1 });
    const firstAttempt = page.waitForRequest(selectedTurn);
    await click("Send message");
    const sent = await firstAttempt;
    const selectedDigest = sent.postDataJSON().procedure_digest;
    assert.match(selectedDigest, /^[0-9a-f]{64}$/);
    await page.getByRole("button", { name: "Clear procedure" }).waitFor();
    await page.waitForFunction(
      (text) =>
        document.querySelector('textarea[aria-label="Message"]')?.value ===
        text,
      combined,
    );
    const secondAttempt = page.waitForRequest(selectedTurn);
    await click("Send message");
    const retried = await secondAttempt;
    assert.equal(retried.url(), sent.url());
    assert.equal(retried.postDataJSON().procedure_digest, selectedDigest);
    assert.equal(retried.postDataJSON().retry, true);
    await page
      .getByText(
        "Unable to confirm completion. Check this chat before resending.",
      )
      .waitFor();
    await page.reload();
    await page.getByRole("button", { name: "Clear procedure" }).waitFor();
    assert.equal(await message.inputValue(), combined);
    const recoveredAttempt = page.waitForRequest(selectedTurn);
    await click("Send message");
    const recoveredProcedure = await recoveredAttempt;
    assert.equal(recoveredProcedure.url(), sent.url());
    assert.equal(
      recoveredProcedure.postDataJSON().procedure_digest,
      selectedDigest,
    );
    assert.equal(recoveredProcedure.postDataJSON().retry, true);
    await page.getByText(/Selected by you/).waitFor();
    assert.match(
      await page.locator("article").last().innerText(),
      /Field desk check/,
    );
    await page.locator("header .breadcrumb").click();
    await click("Knowledge base");
    await click("Procedures for Field · Ireland");
    const amendField = page
      .locator(".catalogueEntry")
      .filter({ has: page.getByText("Field desk check", { exact: true }) })
      .getByRole("button", { name: "Review or amend" });
    await amendField.click();
    await page
      .getByLabel("When to stop")
      .fill("Hold until the carton is confirmed.");
    await click("Preview procedure");
    await click("Approve procedure");
    await page.getByText(/Approved · Revision 2/).waitFor();
    await amendField.click();
    await click("Revoke");
    await click("Confirm revocation");
    await page.getByText(/Revoked · Revision 3/).waitFor();
    await page.keyboard.press("Escape");
    await message.fill("Check the barcode again.");
    await click("Send message");
    await page.locator("article").last().locator("p.response").waitFor();
    assert.equal(await page.getByText(/Operator checklist/).count(), 2);
    await click("Open campaign evidence →");
    await page
      .getByText(/0 platform answers · 1 accepted web result/)
      .waitFor();
    await page.goto(base + "/?lead=shortlist");
    await page.locator(".lead h1").waitFor();
  }
  await exerciseConnections();
  await page.getByRole("button", { name: /Explore shopper occasions/ }).click();
  await click("Send message");
  const results = page.getByRole("region", { name: "Shopper occasions" });
  await results.waitFor();
  const saved = page.url();
  assert(new URL(saved).searchParams.get("chat"));
  console.log("restart");
  assert.equal((await lines.next()).value, "ready");
  await page.reload();
  await results.waitFor();
  await results.getByRole("button", { name: "Meta Muse" }).click();
  assert.equal(await results.locator(".ocRow").count(), 4);
  const next = await context.newPage();
  next.on("pageerror", (error) => errors.push(error.message));
  await next.goto(base + "/login");
  await login(codes[1], next);
  const staleLogout = page.waitForResponse(base + "/logout");
  await click("Sign out");
  assert.equal((await staleLogout).status(), 401);
  await next.reload();
  await next.locator(".lead h1").waitFor();
  await page.goto(saved);
  await page
    .getByText(
      /Open home|Unknown project|load the workspace|unavailable|not found/i,
    )
    .first()
    .waitFor();
  assert.equal(await results.count(), 0);
  await page.goto(base);
  await click("Sign out");
  await login(codes[0]);
  await page.goto(saved);
  await results.waitFor();
  assert.deepEqual(errors, []);
  console.log("passed");
} finally {
  await browser.close();
}

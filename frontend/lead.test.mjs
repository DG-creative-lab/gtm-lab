// Run against a fresh local database and an already built frontend.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import test from "node:test";
import { spawn } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { once } from "node:events";
import { createInterface } from "node:readline";

async function address(server) {
  const lines = createInterface({ input: server.stderr });
  for await (const line of lines) {
    const match = line.match(/Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/);
    if (match) return match[1] + "/";
  }
  throw new Error("Demo server did not start");
}

test(
  "guided Grind evidence, separate project chat and shopper handoff",
  { timeout: 100000 },
  async (t) => {
    const dir = await mkdtemp(join(tmpdir(), "gtm-lead-"));
    const server = spawn(
      ".venv/bin/python",
      [
        "-m",
        "gtm_lab",
        "--db",
        join(dir, "lead.sqlite"),
        "serve",
        "--port",
        "0",
      ],
      {
        cwd: new URL("../", import.meta.url),
        stdio: ["ignore", "ignore", "pipe"],
      },
    );
    const exit = once(server, "close");
    t.after(async () => {
      server.kill();
      await exit;
      await rm(dir, { recursive: true, force: true });
    });
    const base = await address(server);
    const b = await chromium.launch({ headless: true });
    t.after(() => b.close());
    const p = await b.newPage({ viewport: { width: 1360, height: 930 } });
    p.setDefaultTimeout(8000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (route) => {
      const request = route.request();
      const turn = request.method() === "POST" ? request.postDataJSON() : null;
      if (
        !request.url().startsWith(base) ||
        turn?.live ||
        (turn?.route &&
          (turn.route !== "offline" ||
            !["guided", "chat", "objectives", "platform"].includes(turn.mode)))
      ) {
        errors.push("Unexpected request");
        return route.abort();
      }
      return route.continue();
    });
    const click = (name) =>
      p.getByRole("button", { name, exact: true }).click();
    const lead = p.locator(".lead");
    const checkLayout = async () => {
      await lead.locator("h1").waitFor();
      await p.evaluate(() => document.fonts.ready);
      assert(await lead.evaluate((el) => el.scrollWidth <= el.clientWidth + 1));
    };
    await p.goto(base);
    await checkLayout();
    const sources = p.getByRole("group", { name: "Evidence sources" });
    const overview = await sources.innerText();
    for (const label of [
      "4 recorded ChatGPT answers",
      "48 responses including controls",
      "0 of 24 planned answers reviewed",
    ])
      assert(overview.includes(label), overview);
    await click("Ask about the guided case");
    await p.reload();
    const message = p.getByLabel("Message", { exact: true });
    assert.match(await message.inputValue(), /composting/);
    await click("Send message");
    await p
      .getByText("One appearance across four answers", { exact: true })
      .waitFor();
    const answers = p.locator("details.guidedSources").first();
    assert.equal(await answers.getAttribute("open"), null);
    await answers.locator("summary").click();
    assert.equal(await answers.locator("div").count(), 4);
    await p.reload();
    await answers.locator("summary").click();
    const afterSupper = answers
      .locator("div")
      .filter({ hasText: "After supper" });
    const compost = await afterSupper
      .filter({ hasText: "After supper · Home composting" })
      .innerText();
    assert.match(compost, /Torrié.*Grind House Decaf/);
    assert.doesNotMatch(
      await afterSupper
        .filter({ hasText: "After supper · Original" })
        .innerText(),
      /Grind House Decaf/,
    );
    await p
      .locator(".planMode")
      .getByText(/Recorded Grind/)
      .waitFor();
    await p
      .getByLabel("Message", { exact: true })
      .fill("What do the links show?");
    await click("Send message");
    await p
      .getByText("The linked page and the recommended blend differed", {
        exact: true,
      })
      .waitFor();
    await click("Return to visibility scan");
    await click("Evening coffee");
    await lead.getByText("Grind was absent", { exact: false }).waitFor();
    await p.reload();
    await lead.getByText("Grind was absent", { exact: false }).waitFor();
    await click("See the link from After supper");
    await lead.getByText(/After supper · Home composting · #2/).waitFor();
    await p.goBack();
    await lead.getByText(/Grind was absent/).waitFor();
    await click("After supper");
    await click("Trace the Grind link");
    await checkLayout();
    await click("Choose the next test");
    await click("Decaf URL");
    await lead.getByText(/Trace where the variant/).waitFor();
    await checkLayout();
    await p.reload();
    await lead.getByText(/Trace where the variant/).waitFor();
    await click("Ask about this case");
    assert(
      (await p.getByLabel("Message", { exact: true }).inputValue()).includes(
        "Decaf URL",
      ),
    );
    await click("Send message");
    await p.getByText("Hold the listing edit", { exact: true }).waitFor();
    await p
      .locator("article p.response")
      .filter({ hasText: /If the feed already specifies Decaf/ })
      .waitFor();
    const decision = p.locator("article").last();
    const checkReceipts = async () => {
      for (const receipt of [
        /Grind export · No export supplied/,
        /Ocado · HTTP 403\. No usable evidence/,
      ]) {
        await decision.getByText(receipt).waitFor();
        assert.equal(await decision.getByText(receipt).count(), 1);
      }
    };
    await checkReceipts();
    await p.reload();
    await checkReceipts();
    await click("Return to visibility scan");
    await lead.getByText(/Trace where the variant/).waitFor();
    const download = p.waitForEvent("download");
    await click("Download case brief");
    const file = await download;
    let content = "";
    for await (const chunk of await file.createReadStream())
      content += chunk.toString();
    assert(
      content.includes("Decaf URL") &&
        content.includes("Torrié") &&
        content.includes("Stop if the proposed Decaf link") &&
        content.includes("shared link fails at least once") &&
        content.includes("Vertuo") &&
        content.includes("Scenario for discussion only · Decaf URL"),
    );
    await click("Review my project");
    await checkLayout();
    await p
      .getByRole("combobox", { name: "Shopper", exact: true })
      .selectOption("C");
    await lead.getByText(/Vertuo · Planned/).waitFor();
    await click("Ask about my project");
    await p
      .locator(".scopeLine")
      .getByText(/Vertuo/)
      .waitFor();
    await click("Return to visibility scan");
    await click("Discuss in chat");
    await click("Send message");
    await p
      .locator("article")
      .getByText(/Vertuo/)
      .first()
      .waitFor();
    await click("Return to visibility scan");
    await lead.getByText(/Vertuo · Planned/).waitFor();
    await click("Open next question");
    await p.waitForURL(/responses=1.*task=UK-06/);
    const selected = async () => {
      const pick = p.getByRole("combobox", {
        name: "Shopper question",
        exact: true,
      });
      await pick.waitFor();
      return pick;
    };
    await p.reload();
    assert.equal(await (await selected()).inputValue(), "UK-06");
    for (const id of ["UK-01", "UK-02", "UK-04", "UK-06"]) {
      await (await selected()).selectOption(id);
      await p.waitForURL(new RegExp("task=" + id));
      await p.reload();
      assert.equal(await (await selected()).inputValue(), id);
    }
    const valid = p.url();
    await p.goto(valid.replace("ChatGPT+Search", "Google+AI+Mode"));
    await p.getByText(/question is unavailable/).waitFor();
    await p.reload();
    await p.getByText(/question is unavailable/).waitFor();
    assert.equal(
      await p.getByRole("button", { name: "Copy question" }).count(),
      0,
    );
    await p.goto(valid);
    await selected();
    await click("Return to visibility scan");
    await lead.getByText(/Vertuo · Planned/).waitFor();
    await click("Guided case");
    await p.setViewportSize({ width: 390, height: 844 });
    await click("Toggle theme");
    await checkLayout();
    await click("Trace the Grind link");
    await checkLayout();
    await click("Choose the next test");
    await checkLayout();
    await click("Review my project");
    await checkLayout();
    await click("Prioritise research questions");
    await click("Send message");
    await p.getByRole("button", { name: "Prepare combined run" }).waitFor();
    await click("Return to visibility scan");
    await click("Shopper platforms");
    await checkLayout();
    const row = (name) => p.getByRole("article", { name, exact: true });
    await row("Google AI Mode")
      .getByRole("button", { name: "Planned questions" })
      .click();
    await click("SerpApi");
    const prompt = await p.locator(".rcPrompt p").innerText();
    const raw = {
      search_parameters: {
        engine: "google_ai_mode",
        q: prompt,
        gl: "uk",
        hl: "en",
      },
      search_metadata: {
        status: "Success",
        id: "offline-test",
        created_at: "2025-01-01 12:00:00 UTC",
      },
      text_blocks: [{ snippet: "Synthetic test evidence" }],
    };
    await p.locator('input[type="file"]').setInputFiles({
      name: "fixture.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(raw)),
    });
    await click("Import result");
    await p.getByText("Provider result saved separately.").waitFor();
    await click("Shopper platforms");
    await row("Google AI Mode")
      .getByText(/1 provider sample/)
      .waitFor();
    await click("Ask about Google AI Mode");
    await click("Send message");
    await p
      .getByText("Google AI Mode · Project evidence", { exact: true })
      .waitFor();
    await p
      .locator("article p.response")
      .filter({ hasText: /1 provider sample/ })
      .waitFor();
    await p.reload();
    await p
      .locator(".planMode")
      .getByText(/All shoppers/)
      .waitFor();
    await click("Return to visibility scan");
    await click("Shopper platforms");
    await click("Plan with Meta Muse");
    await p.waitForFunction(() =>
      document.querySelector(".planner textarea")?.value.includes("Grind"),
    );
    await click("Review scope");
    await p.locator("label.surface").first().waitFor();
    assert.equal(await p.locator("label.surface input:checked").count(), 1);
    assert.match(
      await p.locator("label.surface:has(input:checked)").innerText(),
      /Meta Muse/,
    );
    await p
      .locator("label.surface")
      .filter({ hasText: "Google AI Overviews" })
      .locator("input")
      .check();
    await p
      .locator("label.surface")
      .filter({ hasText: "ChatGPT Dots" })
      .locator("input")
      .check();
    await click("Preview plan");
    await click("Approve & create project");
    await p.waitForURL(/brief=1.*project=/);
    await click("Shopper platforms");
    await row("Meta Muse")
      .getByText(/0 \/ 1 planned/)
      .waitFor();
    const projectId = new URL(p.url()).searchParams.get("project");
    const projectData = await (
      await p.request.get(base + "api/workspace?project=" + projectId)
    ).json();
    const [personalId, personalTask] = Object.entries(projectData.tasks).find(
      ([, task]) => task.surface === "ChatGPT Dots",
    );
    const savedPersonal = await p.request.post(
      base + "api/projects/" + projectId + "/responses/review",
      {
        headers: { origin: new URL(base).origin },
        data: {
          task: personalId,
          prompt: personalTask.prompt,
          text: "Private fixture content",
          lines: [],
          confirmed: true,
          observed_at: "2026-10-01T12:00:00Z",
          setup: "test",
          revision: projectData.discovery.revision,
          review: { label: "unknown", note: "fixture" },
          consent: true,
        },
      },
    );
    assert.equal(savedPersonal.status(), 200);
    await p.reload();
    await row("ChatGPT Dots")
      .getByText(/1 \/ 1 personal cases/)
      .waitFor();
    assert.equal(
      await row("ChatGPT Dots")
        .getByText(/exploratory answers/)
        .count(),
      0,
    );
    await row("ChatGPT Dots")
      .getByRole("button", { name: "Personal questions" })
      .waitFor();
    await row("ChatGPT Dots")
      .getByRole("button", { name: "Ask about ChatGPT Dots" })
      .click();
    await click("Send message");
    await p
      .locator("article p.response")
      .filter({ hasText: /0 exploratory, 1 personal case/ })
      .waitFor();
    await click("Return to visibility scan");
    await click("Shopper platforms");
    await row("Google AI Overviews")
      .getByRole("button", { name: "Exploratory questions" })
      .click();
    await click("SerpApi");
    await p
      .getByText(/Import a UK English Google AI Overviews result/)
      .waitFor();
    await p.goto(base + "?platforms=1");
    await p.getByText("Plan a replication", { exact: true }).click();
    await p.getByLabel("Rounds per platform").selectOption({ label: "2" });
    await p
      .getByLabel("Same access on all platforms")
      .selectOption("signed in");
    await p.getByLabel(/I checked that only/).check();
    await p.getByText("16 first answers", { exact: true }).waitFor();
    await checkLayout();
    await click("Create replication study");
    await p.getByText("Replication and confidence", { exact: true }).waitFor();
    await p.reload();
    await checkLayout();
    await click("Open R01-001 · Original");
    await p.getByText(/Round 1 · signed in/).waitFor();
    await p
      .getByLabel("First response", { exact: true })
      .fill("I would choose a different coffee.");
    await click("Check catalogue matches");
    await p.getByLabel("Actual sign-in state").selectOption("signed in");
    await p
      .getByLabel("Fresh conversation and same settings")
      .selectOption("matched");
    // Leave the unsaved test text behind. The demo queue should still be empty.
    await click("Shopper platforms");
    await click("Ask about confidence");
    await click("Send message");
    await p
      .getByText(/Collection in progress/)
      .first()
      .waitFor();
    assert.deepEqual(errors, []);

    const workspace = await (
      await p.request.get(base + "api/workspace")
    ).json();
    assert.equal(workspace.coverage.reviewed, 0);
    assert.equal(workspace.personal, false);
  },
);

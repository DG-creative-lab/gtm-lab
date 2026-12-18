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
  { timeout: 60000 },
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
        (turn?.route &&
          (turn.route !== "offline" ||
            !["guided", "chat", "objectives"].includes(turn.mode)))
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
    await click("Ask about this case");
    await click("Send message");
    await p
      .getByText("One appearance across four answers", { exact: true })
      .waitFor();
    await p.reload();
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
        content.includes("Vertuo") &&
        content.includes("Scenario for discussion only · Decaf URL"),
    );
    await click("Review my project");
    await checkLayout();
    await p
      .getByRole("combobox", { name: "Shopper", exact: true })
      .selectOption("C");
    await lead.getByText(/Vertuo · Planned/).waitFor();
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
    await p.waitForURL(/responses=1/);
    await click("Return to visibility scan");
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
    assert.deepEqual(errors, []);

    const workspace = await (
      await p.request.get(base + "api/workspace")
    ).json();
    assert.equal(workspace.coverage.reviewed, 0);
    assert.equal(workspace.personal, false);
  },
);

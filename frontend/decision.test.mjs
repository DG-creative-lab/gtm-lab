// Local UI fixture; the API snapshots are generated from a temporary offline database.
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createServer } from "node:http";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright-core";

const root = fileURLToPath(new URL("..", import.meta.url));
const dist = path.join(root, "frontend", "dist");
const snapshots = JSON.parse(
  execFileSync(
    path.join(root, ".venv", "bin", "python"),
    [path.join(root, "tests", "decision_browser_fixture.py")],
    {
      cwd: root,
      env: { ...process.env, PYTHONPATH: root },
      encoding: "utf8",
      maxBuffer: 10_000_000,
    },
  ),
);

async function setup(t, initial) {
  let workspace = snapshots[initial];
  let blockRefresh = false;
  let lastAction;
  const server = createServer(async (req, res) => {
    const pathname = new URL(req.url, "http://localhost").pathname;
    if (pathname === "/api/workspace") {
      res.writeHead(blockRefresh ? 503 : 200, {
        "Content-Type": "application/json",
      });
      res.end(JSON.stringify(blockRefresh ? {} : workspace));
      return;
    }
    if (pathname === "/api/projects/grind/decision" && req.method === "POST") {
      let body = "";
      for await (const chunk of req) body += chunk;
      lastAction = JSON.parse(body).action;
      workspace = snapshots[lastAction === "approve" ? "approved" : "stopped"];
      blockRefresh = lastAction === "approve";
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify(workspace.decision));
      return;
    }
    const target = pathname === "/" ? "/index.html" : pathname;
    try {
      const extension = path.extname(target);
      const types = {
        ".html": "text/html",
        ".js": "text/javascript",
        ".css": "text/css",
        ".svg": "image/svg+xml",
      };
      const contents = await readFile(path.join(dist, target));
      res.writeHead(200, {
        "Content-Type": types[extension] || "application/octet-stream",
      });
      res.end(contents);
    } catch {
      res.writeHead(404);
      res.end();
    }
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const browser = await chromium.launch({ headless: true });
  t.after(async () => {
    await browser.close();
    server.close();
  });
  const page = await browser.newPage();
  await page.route("**/*", (route) =>
    new URL(route.request().url()).hostname === "127.0.0.1"
      ? route.continue()
      : route.abort(),
  );
  await page.goto(`http://127.0.0.1:${server.address().port}/?decision=1`);
  return {
    page,
    allowRefresh: () => (blockRefresh = false),
    action: () => lastAction,
  };
}

test("saved decision hides stale draft and can retry a failed refresh", async (t) => {
  const { page, allowRefresh } = await setup(t, "draft");
  await page.getByRole("status").filter({ hasText: "Draft" }).waitFor();
  await page.getByLabel("Reviewer", { exact: true }).fill("Reviewer");
  await page.getByLabel("Execution owner", { exact: true }).fill("Owner");
  await page.getByLabel("Decision rationale").fill("Offline fixture");
  await page.getByRole("button", { name: "Approve staging only" }).click();
  await page
    .getByRole("alert")
    .filter({ hasText: "could not be refreshed" })
    .waitFor();
  assert.equal(
    await page.getByRole("button", { name: "Approve staging only" }).count(),
    0,
  );
  assert.match(await page.getByRole("status").innerText(), /Decision saved/);
  allowRefresh();
  await page.getByRole("button", { name: "Retry refresh" }).click();
  await page.getByRole("status").filter({ hasText: "Approved" }).waitFor();
  assert.equal(
    await page
      .getByText(
        "Couldn’t load the workspace. Check the local server and retry.",
      )
      .count(),
    0,
  );
});

test("superseded active decision can be stopped from the UI", async (t) => {
  const { page, action } = await setup(t, "stale");
  await page.getByRole("status").filter({ hasText: "Review again" }).waitFor();
  assert.equal(
    await page.getByRole("button", { name: "Reopen for review" }).count(),
    0,
  );
  await page.getByLabel("Reason to stop", { exact: true }).fill("Offline stop");
  await page.getByRole("button", { name: "Stop staging" }).click();
  await page.getByRole("status").filter({ hasText: "Stopped" }).waitFor();
  assert.equal(
    await page.getByRole("button", { name: "Reopen for review" }).count(),
    1,
  );
  assert.equal(action(), "stop");
});

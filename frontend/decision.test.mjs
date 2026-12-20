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

async function setup(t, initial, withReview = false) {
  let workspace = structuredClone(snapshots[initial]);
  if (withReview === "objectives-fernwick") workspace.chats[0].id = "fixture";
  if (withReview && withReview !== "objectives-fernwick") {
    workspace.entries = [
      {
        slot: "field:unrelated",
        task: "old-task",
        origin: "exploration",
        surface: "ChatGPT Search",
        observed_at: "2026-01-02",
        prompt: "Different record",
        text: "Unrelated answer",
        review: { label: "unknown", note: "" },
      },
      {
        slot: "field:qualifying",
        task: "old-task",
        origin: "exploration",
        surface: "ChatGPT Search",
        observed_at: "2026-01-01",
        prompt: "Qualifying question",
        text: "Qualifying saved answer",
        review: { label: "unknown", note: "" },
      },
    ];
    workspace.history = [
      {
        id: "review-run",
        question: {
          text: "Review the campaign end to end",
          case: workspace.campaign.default_case,
          view: "simple",
        },
        result: {
          origin: "offline",
          status: "complete",
          events: [],
          report: {
            title: "Campaign review",
            answer: "Review the evidence",
            workflow: {
              state: "review",
              snapshot: "0123456789abcdef",
              shopper: "Shopper",
              owner: "Operator",
              action: "Review the evidence",
              steps: [],
              hypothesis: {
                title: "Check destination",
                signal: "Shared page",
                prediction: "Test it",
                tasks: ["old-task"],
                records: [{ task: "old-task", slot: "field:qualifying" }],
                rival: "Alternative",
                stop: "Stop if unsupported",
              },
            },
          },
        },
      },
    ];
  }
  if (
    ["autonomous", "autonomous-legacy", "autonomous-incomplete"].includes(
      withReview,
    )
  ) {
    const run = workspace.history[0];
    const leading = {
      title: "Check destination",
      signal: "Shared page",
      rival: "Alternative",
      stop: "Stop if unsupported",
      tasks: ["old-task"],
      ...(withReview === "autonomous"
        ? { records: [{ task: "old-task", slot: "field:qualifying" }] }
        : {}),
    };
    run.result.report = {
      title: "Hold the change",
      answer: "Investigate the incompatible endorsement.",
      owner: "Operator",
      stage: "Review again",
    };
    run.result.autonomy = {
      snapshot: "0123456789abcdef",
      budget: 4,
      shopper: "Shopper",
      plans: [
        {
          remaining: ["propose_hypotheses"],
          changed: false,
          decision: "continue",
          evidence: [],
        },
        {
          remaining: [],
          changed: false,
          decision: "hold",
          evidence: ["propose_hypotheses"],
        },
      ],
    };
    run.result.events = [
      {
        tool: "propose_hypotheses",
        result: { title: "Hypothesis", answer: "Evidence", leading },
      },
    ];
  }
  if (withReview === "autonomous-incomplete") {
    const run = workspace.history[0].result;
    run.status = "incomplete";
    run.message =
      "Check reviewed shopper coverage before a staging handoff. You can still open the current decision.";
    delete run.report;
    run.autonomy.plans = [
      {
        remaining: ["review_campaign_decision"],
        changed: false,
        decision: "continue",
        evidence: [],
      },
    ];
    run.events = [
      {
        tool: "review_campaign_decision",
        result: {
          title: "Decision",
          answer: "Staging needs review",
          stage: "Review again",
        },
      },
    ];
  }
  if (withReview === "lead-support") {
    workspace.entries[0].slot = "field:old-task";
    workspace.tasks["old-task"] = {
      prompt: "Qualifying question",
      surface: "ChatGPT Search",
      label: "Shopper",
      track: "Exploratory",
      fit: "Fits",
      guidance: "Capture",
      repeat: 1,
    };
  }
  if (
    [
      "comparison-current",
      "comparison-reconciled",
      "comparison-stale",
      "comparison-legacy",
      "comparison-pending",
      "comparison-mixed-current",
      "comparison-mixed-stale",
      "comparison-mixed-pending",
    ].includes(withReview)
  ) {
    const comparison = {
      snapshot: "snapshot-original",
      brand: "Grind",
      planned: 2,
      reviewed: 0,
      matched: 0,
      evidence: "Operator-reviewed platform answers",
      total: { answers: 0, top3: 0, picks: 0, verified: 0, unresolved: 0 },
      platforms: [],
      blocks: [],
      limits: "Historical evidence only.",
      tests: [
        {
          title: "Complete matched questions",
          hypothesis: "Missing evidence",
          action: "Review answers",
          slots: [],
        },
      ],
    };
    if (withReview === "comparison-reconciled") {
      comparison.platforms = [
        { surface: "ChatGPT Search" },
        { surface: "Meta Muse" },
      ];
      comparison.blocks = [
        {
          case: "base",
          shopper: "UK shopper",
          repeat: 1,
          prompt: "Which decaf?",
          fit: "Fits",
          aligned: true,
          pending: [],
          answers: [
            {
              slot: "UK-01",
              surface: "ChatGPT Search",
              review: "verified",
              rank: 1,
              picked: true,
              observed: "2026-10-01T00:00:00Z",
              session: "signed out",
              verified: false,
              products: [
                {
                  name: "Grind House Decaf",
                  byline: "",
                  displayed: "",
                  rank: 1,
                  pick: true,
                  identity: "Listing match",
                  target: true,
                  url: "",
                  current_match: {
                    state: "Candidate",
                    reason: "The listing is a different product.",
                  },
                  flags: [],
                },
              ],
            },
          ],
        },
      ];
    }
    if (withReview === "comparison-legacy") delete comparison.snapshot;
    workspace.comparison = {
      ...comparison,
      snapshot: [
        "comparison-current",
        "comparison-reconciled",
        "comparison-pending",
        "comparison-mixed-current",
        "comparison-mixed-pending",
      ].includes(withReview)
        ? "snapshot-original"
        : "snapshot-new",
      reviewed: 2,
    };
    if (
      ["comparison-pending", "comparison-mixed-pending"].includes(withReview)
    ) {
      workspace.comparison.platforms = [
        { surface: "ChatGPT Search" },
        { surface: "Meta Muse" },
      ];
      workspace.projects.push({ id: "other-project", name: "Other project" });
      workspace.history[0].id = "11111111-1111-4111-8111-111111111111";
      workspace.history[0].result.evaluation = {
        version: "test",
        workflow: {
          completed: true,
          evidence: true,
          unique_tools: true,
          unique_skills: true,
        },
        steps: [],
        output: { state: "unscored", notes: [], lessons: {} },
      };
    }
    workspace.history[0].result.report = {
      title: "Cross-platform recommendations",
      answer: "Old comparison: 0 reviewed",
      comparison,
    };
    if (withReview.startsWith("comparison-mixed-")) {
      workspace.history[0].result.report = {
        title: "Campaign brief",
        answer: "Retained campaign goal",
      };
      workspace.history[0].result.commentary =
        "Old mixed comparison commentary";
      workspace.history[0].result.events = [
        {
          tool: "compare_recommendations",
          result: {
            title: "Comparison",
            answer: "Old comparison details",
            comparison,
          },
        },
        {
          tool: "read_brief",
          result: { title: "Campaign brief", answer: "Retained campaign goal" },
        },
      ];
    }
  }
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
  await page.goto(
    `http://127.0.0.1:${server.address().port}/${withReview ? "?project=grind&chat=fixture" : "?decision=1"}`,
  );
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

test("campaign evidence opens the exact saved record when a task is reused", async (t) => {
  const { page } = await setup(t, "draft", true);
  await page
    .getByRole("button", { name: "Review supporting answer · old-task" })
    .click();
  const record = page.locator("details.rcArchive[open]");
  await record.waitFor();
  assert.match(await record.innerText(), /Qualifying saved answer/);
  assert.doesNotMatch(await record.innerText(), /Unrelated answer/);
  assert.match(page.url(), /response=field%3Aqualifying/);
  await page.reload();
  await page.locator("details.rcArchive[open]").waitFor();
  assert.match(
    await page.locator("details.rcArchive[open]").innerText(),
    /Qualifying saved answer/,
  );
});

test("autonomous trace opens the qualifying saved answer and retains staging access", async (t) => {
  const { page } = await setup(t, "draft", "autonomous");
  await page.getByRole("button", { name: "Open current decision" }).waitFor();
  await page
    .getByRole("button", { name: "Open supporting answer · old-task" })
    .click();
  await page.locator("details.rcArchive[open]").waitFor();
  assert.match(
    await page.locator("details.rcArchive[open]").innerText(),
    /Qualifying saved answer/,
  );
  assert.match(page.url(), /response=field%3Aqualifying/);
  await page.reload();
  await page.locator("details.rcArchive[open]").waitFor();
  assert.match(
    await page.locator("details.rcArchive[open]").innerText(),
    /Qualifying saved answer/,
  );
});

test("old autonomous trace without record slots offers no incorrect link", async (t) => {
  const { page } = await setup(t, "draft", "autonomous-legacy");
  await page
    .getByText("Run a new campaign review to link the supporting records.")
    .waitFor();
  assert.equal(
    await page
      .getByRole("button", { name: "Open supporting answer · old-task" })
      .count(),
    0,
  );
  await page.getByRole("button", { name: "Open current decision" }).click();
  await page.getByRole("status").filter({ hasText: "Draft" }).waitFor();
});

test("an incomplete autonomous handoff still opens the current staging decision", async (t) => {
  const { page } = await setup(t, "draft", "autonomous-incomplete");
  await page
    .getByText(/Check reviewed shopper coverage before a staging handoff/)
    .waitFor();
  await page.getByRole("button", { name: "Open current decision" }).click();
  await page.getByRole("status").filter({ hasText: "Draft" }).waitFor();
});

for (const { mode, button, notice } of [
  {
    mode: "objectives",
    button: "Prioritise research questions",
    notice: /Up to 4 checks of saved evidence/,
  },
  {
    mode: "research",
    button: "Research live product links",
    notice: /Sending this question allows up to 4 public page reads/,
  },
  {
    mode: "selection",
    button: "Select research sources",
    notice: /Sending allows up to 4 public page reads/,
  },
]) {
  test(`interrupted ${mode} restores its consent mode and retries the same operation`, async (t) => {
    const { page } = await setup(t, "draft");
    const attempts = [];
    await page.route("**/api/workspace?*", async (route) => {
      const response = await route.fetch();
      const workspace = await response.json();
      if (attempts.length)
        workspace.chats = [
          { id: "test-chat", title: attempts[0].body.text.slice(0, 68) },
        ];
      await route.fulfill({ response, json: workspace });
    });
    await page.route("**/api/projects/grind/chats", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ id: "test-chat" }),
      });
    });
    await page.route(
      "**/api/projects/grind/chats/test-chat/*",
      async (route) => {
        attempts.push({
          url: route.request().url(),
          body: route.request().postDataJSON(),
        });
        await route.fulfill({
          status: 503,
          contentType: "application/json",
          body: "{}",
        });
      },
    );
    await page
      .getByRole("button", { name: "Project brief", exact: true })
      .click();
    await page.getByRole("button", { name: button }).click();
    await page.getByText(notice).waitFor();
    const draft = await page
      .getByLabel("Message", { exact: true })
      .inputValue();
    await page.getByRole("button", { name: "Send message" }).click();
    await page
      .getByRole("alert")
      .filter({ hasText: "Request failed" })
      .waitFor();
    assert.equal(attempts[0].body.mode, mode);
    assert.equal(
      await page.getByLabel("Message", { exact: true }).inputValue(),
      draft,
    );
    await page
      .getByRole("button", { name: "Project brief", exact: true })
      .click();
    await page
      .locator("button.chatlink")
      .filter({ hasText: draft.slice(0, 30) })
      .click();
    await page.getByText(notice).waitFor();
    assert.equal(
      await page.getByLabel("Message", { exact: true }).inputValue(),
      draft,
    );
    await page.getByRole("button", { name: "Send message" }).click();
    await page
      .getByRole("alert")
      .filter({ hasText: "Request failed" })
      .waitFor();
    assert.equal(attempts.length, 2);
    assert.equal(attempts[1].url, attempts[0].url);
    assert.equal(attempts[1].body.mode, mode);
    assert.equal(attempts[1].body.retry, true);
  });
}

for (const { kind, question, slot, saved } of [
  {
    kind: "baseline",
    question: "How often does the platform recommend the product",
    slot: "T1",
    saved: false,
  },
  {
    kind: "safety",
    question: "Why did an unsuitable shopper receive this recommendation",
    slot: "W1",
    saved: true,
  },
  {
    kind: "uncertain",
    question: "Which product did the ambiguous response actually recommend",
    slot: "T1",
    saved: true,
  },
]) {
  test(`non-Grind ${kind} opens the planned capture`, async (t) => {
    const { page } = await setup(t, `fernwick-${kind}`, "objectives-fernwick");
    const priority = page
      .locator(".campaignPath .step")
      .filter({ hasText: question });
    await priority.getByRole("button", { name: /Open response/ }).click();
    await page.getByRole("heading", { name: "Review a capture" }).waitFor();
    assert.equal(
      await page.getByLabel("Planned observation").inputValue(),
      slot,
    );
    if (saved) {
      await page.getByText("Synthetic capture", { exact: true }).waitFor();
    } else {
      await page.getByLabel("Answer", { exact: true }).fill("Example response");
      assert.equal(
        await page.getByLabel("Answer", { exact: true }).inputValue(),
        "Example response",
      );
    }
  });
}

test("interrupted combined research restores its scope and retries the same operation", async (t) => {
  const { page } = await setup(t, "fernwick-baseline", "objectives-fernwick");
  const attempts = [];
  await page.route("**/api/projects/*/chats/*/*", async (route) => {
    attempts.push({
      url: route.request().url(),
      body: route.request().postDataJSON(),
    });
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: "{}",
    });
  });
  await page.getByRole("button", { name: "Prepare combined run" }).click();
  await page.getByText(/Combined research.*4 checks total/).waitFor();
  const draft = await page.getByLabel("Message", { exact: true }).inputValue();
  await page.getByRole("button", { name: "Send message" }).click();
  await page.getByRole("alert").filter({ hasText: "Request failed" }).waitFor();
  assert.equal(attempts[0].body.mode, "programme");
  assert.equal(attempts[0].body.page_limit, 0);
  assert.ok(attempts[0].body.agenda_id);
  await page
    .getByRole("button", { name: "Project brief", exact: true })
    .click();
  await page.locator("button.chatlink").filter({ hasText: "Research" }).click();
  await page.getByText(/Combined research.*4 checks total/).waitFor();
  assert.equal(
    await page.getByLabel("Message", { exact: true }).inputValue(),
    draft,
  );
  await page.getByRole("button", { name: "Send message" }).click();
  await page.getByRole("alert").filter({ hasText: "Request failed" }).waitFor();
  assert.equal(attempts[1].url, attempts[0].url);
  assert.equal(attempts[1].body.retry, true);
  assert.equal(attempts[1].body.agenda_id, attempts[0].body.agenda_id);
  assert.equal(attempts[1].body.page_limit, attempts[0].body.page_limit);
});

test("stale combined report labels historical findings and hides next steps", async (t) => {
  const { page } = await setup(
    t,
    "fernwick-programme-stale",
    "objectives-fernwick",
  );
  const report = page.getByRole("region", { name: "Combined research report" });
  await report.getByText(/findings are historical/).waitFor();
  const article = page.locator("article").filter({ has: report });
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
    true,
  );
  assert.equal(await report.getByText("Next step", { exact: true }).count(), 0);
  await report.getByRole("button", { name: "Refresh priorities" }).click();
  await page.getByText(/Research objectives.*4 checks/).waitFor();
});

test("current combined report keeps its next steps", async (t) => {
  const { page } = await setup(
    t,
    "fernwick-programme-fresh",
    "objectives-fernwick",
  );
  const report = page.getByRole("region", { name: "Combined research report" });
  await report.waitFor();
  assert.equal(await report.getByText(/findings are historical/).count(), 0);
  assert.ok((await report.getByText("Next step", { exact: true }).count()) > 0);
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  const article = page.locator("article").filter({ has: report });
  const copy = article.getByRole("button", { name: "Copy answer" });
  assert.equal(await copy.isEnabled(), true);
  await copy.click();
  assert.match(
    await page.evaluate(() => navigator.clipboard.readText()),
    /Investigated/,
  );
});

for (const { kind, stale } of [
  { kind: "programme-revised", stale: true },
  { kind: "programme-restored", stale: false },
]) {
  test(`combined report reflects ${kind} agenda status`, async (t) => {
    const { page } = await setup(t, `fernwick-${kind}`, "objectives-fernwick");
    const report = page.getByRole("region", {
      name: "Combined research report",
    });
    await report.waitFor();
    const article = page.locator("article").filter({ has: report });
    assert.equal(
      await report.getByText(/findings are historical/).count(),
      stale ? 1 : 0,
    );
    assert.equal(
      (await report.getByText("Next step", { exact: true }).count()) > 0,
      !stale,
    );
    assert.equal(
      await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
      stale,
    );
    if (stale) {
      await report.getByRole("button", { name: "Refresh priorities" }).click();
      await page.getByText(/Research objectives.*4 checks/).waitFor();
    }
  });
}

test("interrupted resume restores its checkpoint and retries the same operation", async (t) => {
  const { page } = await setup(t, "resume", "objectives-fernwick");
  const attempts = [];
  await page.route("**/api/projects/*/chats/*/*", async (route) => {
    attempts.push({
      url: route.request().url(),
      body: route.request().postDataJSON(),
    });
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: "{}",
    });
  });
  await page
    .getByRole("region", { name: "Research checkpoint" })
    .getByRole("button", { name: "Resume research", exact: true })
    .click();
  const draft = await page.getByLabel("Message", { exact: true }).inputValue();
  await page.getByRole("button", { name: "Send message" }).click();
  await page.getByRole("alert").filter({ hasText: "Request failed" }).waitFor();
  assert.equal(attempts[0].body.mode, "resume");
  assert.ok(attempts[0].body.evidence_snapshot);
  assert.equal(attempts[0].body.page_limit, undefined);
  await page
    .getByRole("button", { name: "Project brief", exact: true })
    .click();
  await page
    .locator("button.chatlink")
    .filter({ hasText: "Resume research" })
    .click();
  assert.equal(
    await page.getByLabel("Message", { exact: true }).inputValue(),
    draft,
  );
  await page.getByRole("button", { name: "Send message" }).click();
  await page.getByRole("alert").filter({ hasText: "Request failed" }).waitFor();
  assert.equal(attempts[1].url, attempts[0].url);
  assert.equal(attempts[1].body.retry, true);
  assert.equal(attempts[1].body.agenda_id, attempts[0].body.agenda_id);
  assert.equal(
    attempts[1].body.evidence_snapshot,
    attempts[0].body.evidence_snapshot,
  );
});

test("a resumed report becomes historical when its original agenda needs revision", async (t) => {
  const { page } = await setup(t, "resume-stale", "objectives-fernwick");
  const report = page
    .getByRole("region", { name: "Combined research report" })
    .filter({ hasText: "carried forward" });
  await report.getByText(/findings are historical/).waitFor();
  const article = page.locator("article").filter({ has: report });
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
    true,
  );
  assert.equal(await report.getByText("Next step", { exact: true }).count(), 0);
});

test("reloaded pending resume restores the original operation and checkpoint", async (t) => {
  const { page } = await setup(t, "resume-pending", "objectives-fernwick");
  const attempts = [];
  await page.route("**/api/projects/*/chats/*/*", async (route) => {
    attempts.push({
      url: route.request().url(),
      body: route.request().postDataJSON(),
    });
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: "{}",
    });
  });
  const checkpoint = page.getByRole("region", { name: "Research checkpoint" });
  await checkpoint.getByText(/operation is unfinished/).waitFor();
  await checkpoint.getByRole("button", { name: "Restore retry draft" }).click();
  const saved = snapshots["resume-pending"].continuation.recovery;
  assert.equal(
    await page.getByLabel("Message", { exact: true }).inputValue(),
    saved.question.text,
  );
  await page.getByRole("button", { name: "Send message" }).click();
  await page.getByRole("alert").filter({ hasText: "Request failed" }).waitFor();
  assert.ok(attempts[0].url.endsWith("/" + saved.operation));
  assert.equal(attempts[0].body.retry, true);
  assert.equal(attempts[0].body.agenda_id, saved.parent);
  assert.equal(attempts[0].body.evidence_snapshot, saved.snapshot);
  assert.equal(attempts[0].body.view, "analyst");
});

test("reloaded pending resume can be discarded to return to its checkpoint", async (t) => {
  const { page } = await setup(t, "resume-pending", "objectives-fernwick");
  let discarded = false;
  await page.route("**/resume/*/abandon", async (route) => {
    discarded = true;
    await route.fulfill({ status: 200, json: { abandoned: true } });
  });
  await page.route("**/api/workspace?*", async (route) => {
    if (discarded) await route.fulfill({ status: 200, json: snapshots.resume });
    else await route.continue();
  });
  const checkpoint = page.getByRole("region", { name: "Research checkpoint" });
  await checkpoint.getByRole("button", { name: "Restore retry draft" }).click();
  assert.ok(await page.getByLabel("Message", { exact: true }).inputValue());
  await checkpoint
    .getByRole("button", { name: "Discard interrupted resume" })
    .click();
  await page
    .getByRole("region", { name: "Research checkpoint" })
    .getByRole("button", { name: "Resume research", exact: true })
    .waitFor();
  assert.equal(discarded, true);
  assert.equal(
    await page.getByLabel("Message", { exact: true }).inputValue(),
    "",
  );
});

test("lead opens the qualifying supporting record", async (t) => {
  const { page } = await setup(t, "draft", "lead-support");
  await page.route("**/api/projects/*/lead?*", async (route) => {
    const q = new URL(route.request().url()).searchParams.get("case");
    await route.fulfill({
      status: 200,
      json: {
        project: "grind",
        case: q,
        example: null,
        warning: null,
        review: {
          title: "Verify hypothesis",
          answer: "Investigate",
          workflow: {
            state: "investigate",
            snapshot: "s",
            shopper: "Shopper",
            owner: "Operator",
            action: "Review",
            steps: [],
            hypothesis: {
              title: "Check destination",
              signal: "Shared page",
              prediction: "Test",
              tasks: ["old-task"],
              records: [{ task: "old-task", slot: "field:qualifying" }],
              rival: "Alternative",
              stop: "Stop",
            },
          },
        },
      },
    });
  });
  await page
    .getByRole("button", { name: "Visibility scan", exact: true })
    .click();
  await page.getByText("What else could explain this?").click();
  await page.getByRole("button", { name: /Open old-task/ }).click();
  const record = page.locator("details.rcArchive[open]");
  await record.waitFor();
  assert.match(await record.innerText(), /Qualifying saved answer/);
  assert.doesNotMatch(await record.innerText(), /Unrelated answer/);
  assert.match(page.url(), /response=field%3Aqualifying/);
  await page.reload();
  await page.locator("details.rcArchive[open]").waitFor();
  assert.match(
    await page.locator("details.rcArchive[open]").innerText(),
    /Qualifying saved answer/,
  );
});

test("lead hides an old review while the refreshed review is pending", async (t) => {
  const { page, allowRefresh } = await setup(t, "draft");
  let releasePost, releaseLead, postSeen, leadSeen;
  const postGate = new Promise((resolve) => {
    releasePost = resolve;
  });
  const leadGate = new Promise((resolve) => {
    releaseLead = resolve;
  });
  const postStarted = new Promise((resolve) => {
    postSeen = resolve;
  });
  const leadStarted = new Promise((resolve) => {
    leadSeen = resolve;
  });
  t.after(() => {
    releasePost();
    releaseLead();
  });
  let leadCalls = 0;
  await page.route("**/api/projects/grind/decision", async (route) => {
    const response = await route.fetch();
    postSeen();
    await postGate;
    await route.fulfill({ response });
  });
  await page.route("**/api/projects/*/lead?*", async (route) => {
    const q = new URL(route.request().url()).searchParams.get("case");
    leadCalls++;
    if (leadCalls > 1) {
      leadSeen();
      await leadGate;
    }
    await route.fulfill({
      status: 200,
      json: {
        project: "grind",
        case: q,
        example: null,
        warning: null,
        review: {
          title: leadCalls === 1 ? "Old decision" : "Updated decision",
          answer: "Review",
          workflow: {
            state: "investigate",
            snapshot: "s",
            shopper: "Shopper",
            owner: "Operator",
            action: "Old next action",
            steps: [],
          },
        },
      },
    });
  });
  await page.getByLabel("Reviewer", { exact: true }).fill("Reviewer");
  await page.getByLabel("Execution owner", { exact: true }).fill("Owner");
  await page.getByLabel("Decision rationale").fill("Offline fixture");
  await page.getByRole("button", { name: "Approve staging only" }).click();
  await postStarted;
  await page
    .getByRole("button", { name: "Visibility scan", exact: true })
    .click();
  await page.getByRole("heading", { name: "Old decision" }).waitFor();
  allowRefresh();
  releasePost();
  await leadStarted;
  assert.equal(
    await page.getByRole("heading", { name: "Old decision" }).count(),
    0,
  );
  assert.equal(await page.getByText("Old next action").count(), 0);
  await page
    .getByRole("status")
    .filter({ hasText: "Checking the project evidence" })
    .waitFor();
  releaseLead();
  await page.getByRole("heading", { name: "Updated decision" }).waitFor();
});

test("lead blocks stale actions during workspace refresh and recovers on retry", async (t) => {
  const { page, allowRefresh } = await setup(t, "draft");
  let releasePost, releaseWorkspace, postSeen, workspaceSeen;
  const postGate = new Promise((resolve) => {
    releasePost = resolve;
  });
  const workspaceGate = new Promise((resolve) => {
    releaseWorkspace = resolve;
  });
  const postStarted = new Promise((resolve) => {
    postSeen = resolve;
  });
  const workspaceStarted = new Promise((resolve) => {
    workspaceSeen = resolve;
  });
  t.after(() => {
    releasePost();
    releaseWorkspace();
  });
  let leadCalls = 0;
  await page.route("**/api/projects/grind/decision", async (route) => {
    const response = await route.fetch();
    postSeen();
    await postGate;
    await route.fulfill({ response });
  });
  await page.route("**/api/projects/*/lead?*", async (route) => {
    const q = new URL(route.request().url()).searchParams.get("case");
    leadCalls++;
    await route.fulfill({
      status: 200,
      json: {
        project: "grind",
        case: q,
        example: null,
        warning: null,
        review: {
          title: leadCalls === 1 ? "Old decision" : "Updated decision",
          answer: "Review",
          workflow: {
            state: "investigate",
            snapshot: "s",
            shopper: "Shopper",
            owner: "Operator",
            action: leadCalls === 1 ? "Old next action" : "Updated action",
            steps: [],
          },
        },
      },
    });
  });
  await page.getByLabel("Reviewer", { exact: true }).fill("Reviewer");
  await page.getByLabel("Execution owner", { exact: true }).fill("Owner");
  await page.getByLabel("Decision rationale").fill("Offline fixture");
  await page.getByRole("button", { name: "Approve staging only" }).click();
  await postStarted;
  await page
    .getByRole("button", { name: "Visibility scan", exact: true })
    .click();
  await page.getByRole("heading", { name: "Old decision" }).waitFor();
  let workspaceCalls = 0;
  await page.route("**/api/workspace?*", async (route) => {
    if (++workspaceCalls === 1) {
      workspaceSeen();
      await workspaceGate;
      await route.fulfill({ status: 503, json: {} });
    } else await route.continue();
  });
  allowRefresh();
  releasePost();
  await workspaceStarted;
  await page
    .getByRole("status")
    .filter({ hasText: "Refreshing the project evidence" })
    .waitFor();
  assert.equal(
    await page.getByRole("heading", { name: "Old decision" }).count(),
    0,
  );
  assert.equal(await page.getByText("Old next action").count(), 0);
  releaseWorkspace();
  await page
    .getByRole("alert")
    .filter({ hasText: "review is unavailable" })
    .waitFor();
  assert.equal(await page.getByText("Old next action").count(), 0);
  await page.getByRole("button", { name: "Retry workspace refresh" }).click();
  await page.getByRole("heading", { name: "Updated decision" }).waitFor();
  assert.equal(await page.getByText("Updated action").count(), 1);
});

for (const mode of [
  "comparison-current",
  "comparison-stale",
  "comparison-legacy",
]) {
  test(`saved ${mode} report marks stale evidence and offers current comparison`, async (t) => {
    const { page } = await setup(t, "draft", mode);
    const article = page.locator("article#turn-review-run");
    await article
      .getByRole("region", { name: "Cross-platform recommendations" })
      .waitFor();
    const stale = mode !== "comparison-current";
    assert.equal(
      await article
        .getByText(/This historical comparison may not reflect/)
        .count(),
      Number(stale),
    );
    assert.equal(
      await article.getByText("Next checks · In priority order").count(),
      Number(!stale),
    );
    assert.equal(
      await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
      stale,
    );
    if (stale) {
      await article
        .getByRole("button", { name: "Run current comparison" })
        .click();
      assert.match(
        await page.getByLabel("Message", { exact: true }).inputValue(),
        /recommendations/i,
      );
    }
  });
}

test("comparison actions remain unavailable during refresh failure and recover after retry", async (t) => {
  const { page } = await setup(t, "draft", "comparison-pending");
  page.setDefaultTimeout(4000);
  const article = page.locator(
    "article#turn-11111111-1111-4111-8111-111111111111",
  );
  await article.getByText("Next checks · In priority order").waitFor();
  let release, started;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const pending = new Promise((resolve) => {
    started = resolve;
  });
  t.after(() => release());
  await page.route("**/reviews/*", (route) =>
    route.fulfill({ status: 200, json: {} }),
  );
  let calls = 0;
  await page.route("**/api/workspace?*", async (route) => {
    if (++calls === 1) {
      started();
      await gate;
      await route.fulfill({ status: 503, json: {} });
    } else if (calls === 3) await route.fulfill({ status: 503, json: {} });
    else await route.continue();
  });
  await article.getByText(/Evaluation ·/).click();
  await article.getByRole("button", { name: "Mark ready" }).click();
  await pending;
  await article.getByText(/Checking current project evidence/).waitFor();
  assert.equal(
    await article.getByText("Next checks · In priority order").count(),
    0,
  );
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
    true,
  );
  await page
    .getByRole("button", { name: "Visibility scan", exact: true })
    .click();
  await page
    .getByRole("status")
    .filter({ hasText: "Refreshing the project evidence" })
    .waitFor();
  await page.goBack();
  await article.getByText(/Checking current project evidence/).waitFor();
  release();
  await article.getByText(/Couldn’t refresh project evidence/).waitFor();
  assert.equal(
    await article.getByText("Next checks · In priority order").count(),
    0,
  );
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
    true,
  );
  await article
    .getByRole("button", { name: "Retry workspace refresh" })
    .click();
  await article.getByText("Next checks · In priority order").waitFor();
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isEnabled(),
    true,
  );
});

test("platform comparison is unavailable during refresh and failure until retry", async (t) => {
  const { page } = await setup(t, "draft", "comparison-pending");
  page.setDefaultTimeout(5000);
  const article = page.locator(
    "article#turn-11111111-1111-4111-8111-111111111111",
  );
  await article.getByText("Next checks · In priority order").waitFor();
  let release, started;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const pending = new Promise((resolve) => {
    started = resolve;
  });
  t.after(() => release());
  await page.route("**/reviews/*", (route) =>
    route.fulfill({ status: 200, json: {} }),
  );
  let calls = 0;
  await page.route("**/api/workspace?*", async (route) => {
    if (++calls === 1) {
      started();
      await gate;
      await route.fulfill({ status: 503, json: {} });
    } else await route.continue();
  });
  await article.getByText(/Evaluation ·/).click();
  await article.getByRole("button", { name: "Mark ready" }).click();
  await pending;
  await page
    .getByRole("button", { name: "Shopper platforms & sources", exact: true })
    .click();
  await page
    .getByRole("status")
    .filter({ hasText: "Comparison checks are unavailable" })
    .waitFor();
  assert.equal(
    await page
      .getByRole("region", { name: "Cross-platform recommendations" })
      .count(),
    0,
  );
  assert.equal(
    await page
      .getByRole("button", { name: "Ask about my project" })
      .isDisabled(),
    true,
  );
  await page
    .getByRole("button", { name: "Visibility scan", exact: true })
    .click();
  await page
    .getByRole("status")
    .filter({ hasText: "Refreshing the project evidence" })
    .waitFor();
  await page
    .getByRole("button", { name: "Shopper platforms & sources", exact: true })
    .click();
  await page
    .getByRole("status")
    .filter({ hasText: "Comparison checks are unavailable" })
    .waitFor();
  release();
  await page
    .getByRole("alert")
    .filter({ hasText: "Comparison checks remain unavailable" })
    .waitFor();
  assert.equal(
    await page
      .getByRole("region", { name: "Cross-platform recommendations" })
      .count(),
    0,
  );
  assert.equal(
    await page
      .getByRole("button", { name: "Ask about my project" })
      .isDisabled(),
    true,
  );
  await page.getByRole("button", { name: "Retry workspace refresh" }).click();
  const comparison = page.getByRole("region", {
    name: "Cross-platform recommendations",
  });
  await comparison.getByText("Next checks · In priority order").waitFor();
  assert.equal(
    await comparison
      .getByRole("button", { name: "Compare in chat" })
      .isEnabled(),
    true,
  );
  assert.equal(
    await page
      .getByRole("button", { name: "Ask about my project" })
      .isEnabled(),
    true,
  );
});

test("a pending project refresh does not block another project's comparison", async (t) => {
  const { page } = await setup(t, "draft", "comparison-pending");
  page.setDefaultTimeout(5000);
  const article = page.locator(
    "article#turn-11111111-1111-4111-8111-111111111111",
  );
  await article.getByText("Next checks · In priority order").waitFor();
  const workspace = await (
    await page.request.get(
      new URL("/api/workspace?project=grind&thread=fixture", page.url()).href,
    )
  ).json();
  const other = structuredClone(workspace);
  other.project = {
    ...other.project,
    id: "other-project",
    name: "Other project",
  };
  other.comparison.snapshot = "other-project-snapshot";
  other.history = [];
  other.chats = [];
  let release, started;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const pending = new Promise((resolve) => {
    started = resolve;
  });
  t.after(() => release());
  await page.route("**/reviews/*", (route) =>
    route.fulfill({ status: 200, json: {} }),
  );
  await page.route("**/api/workspace?*", async (route) => {
    const project = new URL(route.request().url()).searchParams.get("project");
    if (project === "other-project")
      return route.fulfill({ status: 200, json: other });
    started();
    await gate;
    await route.fulfill({ status: 503, json: {} });
  });
  await article.getByText(/Evaluation ·/).click();
  await article.getByRole("button", { name: "Mark ready" }).click();
  await pending;
  await page
    .getByRole("button", { name: "Other project", exact: true })
    .click();
  await page.waitForURL(/project=other-project/);
  await page
    .getByRole("button", { name: "Shopper platforms & sources", exact: true })
    .click();
  const comparison = page.getByRole("region", {
    name: "Cross-platform recommendations",
  });
  await comparison.getByText("Next checks · In priority order").waitFor();
  assert.equal(
    await comparison
      .getByRole("button", { name: "Compare in chat" })
      .isEnabled(),
    true,
  );
  release();
  await comparison.getByText("Next checks · In priority order").waitFor();
  assert.equal(
    await comparison
      .getByRole("button", { name: "Compare in chat" })
      .isEnabled(),
    true,
  );
});

for (const mode of ["comparison-mixed-current", "comparison-mixed-stale"]) {
  test(`mixed turn ${mode} uses the comparison event for freshness`, async (t) => {
    const { page } = await setup(t, "draft", mode);
    const article = page.locator("article#turn-review-run");
    await article.getByRole("button", { name: "Copy answer" }).waitFor();
    const stale = mode.endsWith("stale");
    assert.equal(
      await article
        .getByText(/This historical comparison may not reflect/)
        .count(),
      Number(stale),
    );
    assert.equal(
      await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
      stale,
    );
    assert.equal(
      await article.getByText("Old mixed comparison commentary").count(),
      Number(!stale),
    );
    if (stale)
      await article
        .getByRole("status")
        .getByText("Retained campaign goal")
        .waitFor();
  });
}

test("mixed comparison remains unavailable throughout a failed refresh and recovers", async (t) => {
  const { page } = await setup(t, "draft", "comparison-mixed-pending");
  page.setDefaultTimeout(5000);
  const article = page.locator(
    "article#turn-11111111-1111-4111-8111-111111111111",
  );
  await article.getByText("Old mixed comparison commentary").waitFor();
  let release, started;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const pending = new Promise((resolve) => {
    started = resolve;
  });
  t.after(() => release());
  await page.route("**/reviews/*", (route) =>
    route.fulfill({ status: 200, json: {} }),
  );
  let calls = 0;
  await page.route("**/api/workspace?*", async (route) => {
    if (++calls === 1) {
      started();
      await gate;
      await route.fulfill({ status: 503, json: {} });
    } else await route.continue();
  });
  await article.getByText(/Evaluation ·/).click();
  await article.getByRole("button", { name: "Mark ready" }).click();
  await pending;
  await article.getByText(/Checking current project evidence/).waitFor();
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
    true,
  );
  await article
    .getByRole("status")
    .getByText("Retained campaign goal")
    .waitFor();
  release();
  await article.getByText(/Couldn’t refresh project evidence/).waitFor();
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isDisabled(),
    true,
  );
  await article
    .getByRole("button", { name: "Retry workspace refresh" })
    .click();
  await article.getByText("Old mixed comparison commentary").waitFor();
  assert.equal(
    await article.getByRole("button", { name: "Copy answer" }).isEnabled(),
    true,
  );
});

test("comparison labels the captured match and shows a changed catalogue finding", async (t) => {
  const { page } = await setup(t, "draft", "comparison-reconciled");
  async function check(region) {
    await region.locator("details.recRow > summary").click();
    await region.getByText("At capture: Listing match").waitFor();
    await region
      .getByText(/Catalogue match when compared: Candidate/)
      .waitFor();
  }
  await check(
    page
      .locator("article#turn-review-run")
      .getByRole("region", { name: "Cross-platform recommendations" }),
  );
  await page
    .getByRole("button", { name: "Shopper platforms & sources", exact: true })
    .click();
  await check(
    page.getByRole("region", { name: "Cross-platform recommendations" }),
  );
});

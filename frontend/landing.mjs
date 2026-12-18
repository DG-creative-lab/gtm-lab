// Operator-only driver. Nothing from a campaign or a model is a navigation target.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const shared = "https://grind.co.uk/products/taster-pack-pods";
const selector = shared + "?variant=40922412449849";
export async function run(
  plan,
  fetchResource = (route) => route.fetch({ maxRedirects: 0, timeout: 15000 }),
) {
  if (
    plan.urls.grind !== shared ||
    plan.urls.variant !== selector ||
    plan.sessions.join(",") !== "AB,BA,BA,AB"
  )
    throw Error("Unexpected design");

  async function sample(page) {
    // Both must be visible and unique. Never match a list of available flavours.
    const note = page.locator("main [blend-step-note-name]:visible");
    const dot = page.locator("main button[blend-dot].is-selected:visible");
    const known = (v) => (["House", "House Decaf"].includes(v) ? v : null);
    const copy = await page.locator("main").innerText({ timeout: 1000 });
    return {
      product:
        copy.includes("10 Pod Box") &&
        copy.includes(
          "10 home-compostable coffee pods in the blend of your choice",
        ),
      label:
        (await note.count()) === 1
          ? known((await note.innerText({ timeout: 500 })).trim())
          : null,
      button:
        (await dot.count()) === 1
          ? known(await dot.getAttribute("data-blend", { timeout: 500 }))
          : null,
    };
  }

  async function visit(page, session, position, arm) {
    const url = plan.urls[arm];
    const row = {
      session,
      position,
      arm,
      url,
      started: new Date().toISOString(),
      samples: [],
      status: null,
      retained: null,
      html: "",
      failure: null,
    };
    try {
      const response = await page.goto(url, {
        waitUntil: "domcontentloaded",
        timeout: 18000,
      });
      row.status = response?.status() ?? null;
      if (row.status === 200 && response.url() === url) {
        const start = performance.now();
        for (const ms of plan.samples_ms) {
          await page.waitForTimeout(
            Math.max(0, ms - (performance.now() - start)),
          );
          row.samples.push({
            ...(await sample(page)),
            ms: Math.round(performance.now() - start),
          });
        }
        const html = await response.text();
        if (html.length <= 3000000) row.html = html;
      }
    } catch (error) {
      row.failure = error.name === "TimeoutError" ? "timeout" : "browser";
    }
    row.retained = [shared, selector].includes(page.url()) ? page.url() : null;
    return row;
  }

  const browser = await chromium.launch({ headless: true });
  const rows = [];
  let stopped = false;
  let active = false;
  try {
    for (const [i, order] of plan.sessions.entries()) {
      const context = await browser.newContext({
        ...plan.context,
        serviceWorkers: "block",
        acceptDownloads: false,
      });
      try {
        const page = await context.newPage();
        let pending;
        await context.routeWebSocket("**/*", (socket) => socket.close());
        await context.route("**/*", async (route) => {
          const request = route.request(),
            u = new URL(request.url());
          const document = request.isNavigationRequest();
          const allowed = document
            ? request.url() === pending && request.frame() === page.mainFrame()
            : ["https://grind.co.uk", "https://cdn.shopify.com"].includes(
                u.origin,
              ) &&
              (u.pathname.startsWith("/cdn/") ||
                u.hostname === "cdn.shopify.com") &&
              ["stylesheet", "font", "script", "image", "media"].includes(
                request.resourceType(),
              );
          if (stopped || request.method() !== "GET" || !allowed)
            return route.abort();
          if (document) pending = null;
          try {
            const response = await fetchResource(route);
            if ([403, 429, 503].includes(response.status())) {
              stopped = true;
              if (rows.length && pending == null && !document && !active) {
                rows.at(-1).failure = "access";
              }
            }
            if (response.status() >= 300 && response.status() < 400)
              return await route.abort();
            await route.fulfill({ response });
          } catch {
            await route.abort().catch(() => {});
          }
        });
        for (const [pos, letter] of [...order].entries()) {
          const arm = letter === "A" ? "grind" : "variant";
          pending = plan.urls[arm];
          if (stopped) {
            rows.push({
              session: i + 1,
              position: pos + 1,
              arm,
              url: pending,
              started: new Date().toISOString(),
              failure: "stopped",
              samples: [],
              retained: null,
              status: null,
              html: "",
            });
            continue;
          }
          active = true;
          const row = await visit(page, i + 1, pos + 1, arm);
          active = false;
          if (stopped) row.failure = "access";
          rows.push(row);
          if (!stopped && row.status !== 200) await page.waitForTimeout(5000);
        }
      } finally {
        await context.close();
      }
    }
    return { browser: browser.version(), rows };
  } finally {
    await browser.close();
  }
}
if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  process.stdout.write(
    JSON.stringify(await run(JSON.parse(readFileSync(0, "utf8")))),
  );
}

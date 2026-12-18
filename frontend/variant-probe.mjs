// Independent, read-only landing observations. There are no campaign-provided URLs.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const base = "https://grind.co.uk/products/taster-pack-pods";
const links = {
  house: base + "?variant=40922412449849",
  dark: base + "?variant=41179960999993",
  shared: base,
};
const restricted = new Set([403, 429, 503]);

async function observe(page) {
  const label = page.locator("main [blend-step-note-name]:visible");
  const selected = page.locator("main button[blend-dot].is-selected:visible");
  const known = (s) =>
    ["House", "Dark", "Light", "House Decaf", "Dark Decaf"].includes(s)
      ? s
      : null;
  const copy = await page.locator("main").innerText({ timeout: 900 });
  return {
    product:
      copy.includes("10 Pod Box") &&
      copy.includes(
        "10 home-compostable coffee pods in the blend of your choice",
      ),
    label:
      (await label.count()) === 1
        ? known((await label.innerText({ timeout: 500 })).trim())
        : null,
    button:
      (await selected.count()) === 1
        ? known(await selected.getAttribute("data-blend", { timeout: 500 }))
        : null,
  };
}

export async function collect(
  arms,
  fetchResource = (route) => route.fetch({ maxRedirects: 0, timeout: 12000 }),
  times = [3000, 5000],
) {
  if (
    ![
      "house,shared",
      "dark,shared",
      "house,dark,shared",
      "dark,house,shared",
    ].includes(arms.join(",")) ||
    arms.some((a) => typeof a !== "string" || !Object.hasOwn(links, a))
  )
    throw Error("Invalid assignment");
  const browser = await chromium.launch({ headless: true });
  const rows = [];
  let stopped = false;
  try {
    for (const arm of arms) {
      const url = links[arm];
      const row = {
        arm,
        url,
        started: new Date().toISOString(),
        status: null,
        retained: false,
        failure: null,
        samples: [],
        html: "",
      };
      rows.push(row);
      if (stopped) {
        row.failure = "stopped";
        continue;
      }
      const context = await browser.newContext({
        locale: "en-GB",
        timezoneId: "Europe/London",
        viewport: { width: 1280, height: 900 },
        serviceWorkers: "block",
        acceptDownloads: false,
      });
      try {
        const page = await context.newPage();
        let pending = true;
        await context.routeWebSocket("**/*", (socket) => socket.close());
        await context.route("**/*", async (route) => {
          const r = route.request(),
            u = new URL(r.url()),
            doc = r.isNavigationRequest();
          const accepted = doc
            ? pending && r.url() === url && r.frame() === page.mainFrame()
            : ["stylesheet", "script", "font", "image"].includes(
                r.resourceType(),
              ) &&
              (u.origin === "https://cdn.shopify.com" ||
                (u.origin === "https://grind.co.uk" &&
                  u.pathname.startsWith("/cdn/")));
          if (stopped || !accepted || r.method() !== "GET")
            return route.abort();
          if (doc) pending = false;
          try {
            const res = await fetchResource(route);
            if (doc) row.status = res.status();
            if (restricted.has(res.status())) stopped = true;
            if (res.status() >= 300 && res.status() < 400)
              return await route.abort();
            await route.fulfill({ response: res });
          } catch {
            await route.abort().catch(() => {});
          }
        });
        const response = await page.goto(url, {
          waitUntil: "domcontentloaded",
          timeout: 17000,
        });
        if (!stopped && response?.status() === 200 && response.url() === url) {
          const start = performance.now();
          for (const t of times) {
            await page.waitForTimeout(
              Math.max(0, t - (performance.now() - start)),
            );
            row.samples.push({
              ...(await observe(page)),
              ms: Math.round(performance.now() - start),
            });
          }
          const html = await response.text();
          if (html.length <= 3000000) row.html = html;
          row.retained = page.url() === url;
        }
      } catch {
        row.failure = "unreadable";
      } finally {
        await context.close();
      }
      if (stopped) row.failure = "access";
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
    JSON.stringify(await collect(JSON.parse(readFileSync(0, "utf8")))),
  );
}

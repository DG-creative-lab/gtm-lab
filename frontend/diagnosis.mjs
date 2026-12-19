// A local three-blend model. No merchant page, scripts, storage or service calls.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";

const { seeds, ids, cases } = JSON.parse(readFileSync(0, "utf8"));
const origin = "https://blend.invalid";
const browser = await chromium.launch({ headless: true });

function markup(seed) {
  return [
    '<!doctype html><meta charset="utf-8">',
    '<link rel="buy" href="/buy/' + ids[seed.buy] + ':1">',
    "<main><h1>10 Pod Box</h1>",
    ...Object.keys(ids).map(
      (name) =>
        '<button blend-dot data-blend="' +
        name +
        '" class="' +
        (name === seed.button ? "is-selected" : "") +
        '">' +
        name +
        "</button>",
    ),
    "<strong blend-step-note-name>" + seed.label + "</strong>",
    '<input type="hidden" name="variant_id" value="' + seed.input + '"></main>',
    '<script>window.theme={currentVariant:{id:"' + seed.theme + '"}};</script>',
  ].join("");
}

async function capture({ arm, saved, rule }, index) {
  const seed = { ...seeds[arm] };
  const selector = arm === "shared" ? null : ids[seed.buy];
  const url = origin + "/ten-pack" + (selector ? "?variant=" + selector : "");
  if (rule === "aligned" && selector) {
    seed.button = seed.label = seed.buy;
    seed.input = seed.theme = selector;
  }
  const context = await browser.newContext({
    serviceWorkers: "block",
    acceptDownloads: false,
    storageState: {
      cookies: [],
      origins: saved
        ? [{ origin, localStorage: [{ name: "blend", value: saved }] }]
        : [],
    },
  });
  try {
    let requests = 0;
    await context.routeWebSocket("**/*", (socket) => socket.close());
    await context.route("**/*", (route) => {
      if (++requests !== 1 || route.request().url() !== url)
        return route.abort();
      return route.fulfill({ contentType: "text/html", body: markup(seed) });
    });
    const page = await context.newPage();
    await page.goto(url, { timeout: 5000 });
    const readings = [];
    for (const stage of ["initial", "start", "settled"]) {
      if (stage !== "initial") {
        await page.evaluate(
          ({ stage, rule, ids }) => {
            const param = new URLSearchParams(location.search).get("variant");
            const linked = Object.keys(ids).find((name) => ids[name] === param);
            const stored = localStorage.getItem("blend");
            const initial = Object.keys(ids).find(
              (name) => ids[name] === window.theme.currentVariant.id,
            );
            let choice = initial;
            if (rule === "preference") choice = stored || linked || initial;
            if (
              (rule === "reset" && stage === "start") ||
              (rule === "late" && stage === "settled") ||
              rule === "link" ||
              rule === "aligned"
            )
              choice = linked || stored || initial;
            for (const el of document.querySelectorAll("[blend-dot]"))
              el.classList.toggle("is-selected", el.dataset.blend === choice);
            document.querySelector("[blend-step-note-name]").textContent =
              choice;
            document.querySelector("input").value = ids[choice];
          },
          { stage, rule, ids },
        );
      }
      readings.push(
        await page.evaluate(() => ({
          label: document.querySelector("[blend-step-note-name]").innerText,
          button: document.querySelector("button.is-selected").dataset.blend,
          field: document.querySelector("input").value,
        })),
      );
    }
    const meta = await page.evaluate(() => ({
      buy: document.querySelector("[rel=buy]").getAttribute("href"),
      theme: window.theme.currentVariant.id,
      saved: localStorage.getItem("blend"),
      selector: new URLSearchParams(location.search).get("variant"),
    }));
    if (requests !== 1 || page.url() !== url)
      throw Error("Unexpected fixture navigation");
    return { index, ...meta, readings };
  } finally {
    await context.close();
  }
}

try {
  const rows = [];
  for (let i = 0; i < cases.length; i += 4)
    rows.push(
      ...(await Promise.all(
        cases.slice(i, i + 4).map((c, j) => capture(c, i + j)),
      )),
    );
  process.stdout.write(JSON.stringify({ browser: browser.version(), rows }));
} finally {
  await browser.close();
}

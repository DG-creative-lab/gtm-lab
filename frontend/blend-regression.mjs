// Only the local fixture and resolver can load. No external product links.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
const plan = JSON.parse(readFileSync(0, "utf8"));
const code = readFileSync(
  new URL("./blend-policy.mjs", import.meta.url),
  "utf8",
);
const origin = "https://ten-pack.invalid";
const browser = await chromium.launch({ headless: true });
const results = [];
try {
  const context = await browser.newContext({
    serviceWorkers: "block",
    acceptDownloads: false,
  });
  let denied = 0;
  await context.routeWebSocket("**/*", (socket) => socket.close());
  await context.route("**/*", (route) => {
    const req = route.request();
    if (req.method() === "GET" && req.url() === origin + "/ten-pack")
      return route.fulfill({
        contentType: "text/html",
        body: '<!doctype html><main><strong></strong><input type="hidden" name="variant_id"><button disabled>Preview only</button><div></div></main>',
      });
    if (req.method() === "GET" && req.url() === origin + "/resolver.mjs")
      return route.fulfill({ contentType: "text/javascript", body: code });
    denied++;
    return route.abort();
  });
  const page = await context.newPage();
  await page.goto(origin + "/ten-pack");
  // Check each history in a deterministic sequence, resetting storage between cases.
  for (const query of plan.queries) {
    const block = await page.evaluate(
      async ({ plan, query }) => {
        const { resolveBlend, displayBlend } = await import("/resolver.mjs");
        const output = [];
        const main = document.querySelector("main"),
          label = main.querySelector("strong"),
          field = main.querySelector("input"),
          action = main.querySelector("button"),
          buttons = main.querySelector("div");
        buttons.replaceChildren(
          ...plan.variants.map((v) => {
            const el = document.createElement("button");
            el.textContent = v.name;
            el.onclick = () => {
              localStorage.setItem("blend", v.name);
              render(v);
            };
            return el;
          }),
        );
        function render(variant) {
          const x = displayBlend(variant);
          main.dataset.theme = x.id ?? "";
          main.dataset.sku = x.sku ?? "";
          label.textContent = x.name;
          field.value = x.id ?? "";
          action.disabled = !x.buy;
          action.dataset.buy = x.buy ?? "";
          for (const el of buttons.children)
            el.classList.toggle("selected", el.textContent === x.name);
          const selected = buttons.querySelectorAll(".selected");
          return [
            label.textContent,
            selected.length === 1
              ? selected[0].textContent
              : selected.length === 0
                ? null
                : "multiple",
            field.value,
            main.dataset.theme,
            main.dataset.sku,
            action.dataset.buy,
            !action.disabled,
            localStorage.getItem("blend"),
          ];
        }
        history.replaceState(null, "", "/ten-pack" + query.search);
        const incoming = location.search;
        history.replaceState(null, "", "/ten-pack");
        for (const [key, policy] of Object.entries(plan.policies)) {
          for (const mode of plan.modes) {
            for (const saved of plan.histories) {
              localStorage.clear();
              if (saved !== null) localStorage.setItem("blend", saved);
              const stages = resolveBlend(
                plan.variants,
                incoming,
                localStorage.getItem("blend"),
                policy,
                mode,
              );
              const readings = stages.map(render);

              // Revisit the shared page without re-seeding storage.

              const back = render(
                resolveBlend(
                  plan.variants,
                  location.search,
                  localStorage.getItem("blend"),
                  policy,
                  mode,
                ).at(-1),
              );
              buttons.children[query.switch].click();
              const changed = render(
                resolveBlend(
                  plan.variants,
                  location.search,
                  localStorage.getItem("blend"),
                  policy,
                  mode,
                ).at(-1),
              );
              output.push([
                key,
                mode,
                incoming,
                saved,
                readings,
                back,
                changed,
              ]);
            }
          }
        }
        return output;
      },
      { plan, query },
    );
    results.push(...block);
  }
  if (denied || !page.url().startsWith(origin + "/"))
    throw Error("Unexpected request");
  process.stdout.write(JSON.stringify({ browser: browser.version(), results }));
} finally {
  await browser.close();
}

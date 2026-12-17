// A self-contained two-blend fixture. No merchant navigation or remote assets.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";
import { sample } from "./landing.mjs";

const { cases, product, context } = JSON.parse(readFileSync(0, "utf8"));
const origin = "https://storefront.invalid";
const selector = "?variant=" + product.variants["House Decaf"].id;
const names = Object.keys(product.variants);

function markup(c) {
  const variants = names.map((name) => {
    const { id, sku } = product.variants[name];
    // URLs are inert strings in schema data. Only the reserved local origin loads.
    const url = "https://grind.co.uk/products/taster-pack-pods?variant=" + id;
    const item = { "@type": "Product", sku, url, name: "10 Pod Box - " + name };
    if (name === "House" || c.listed)
      item.offers = {
        "@type": "Offer",
        url,
        price: product.price,
        priceCurrency: "GBP",
        availability: "https://schema.org/InStock",
      };
    return item;
  });
  const schema = {
    "@context": "https://schema.org",
    "@type": "ProductGroup",
    productGroupID: product.group,
    brand: { name: "Grind" },
    url: "https://grind.co.uk/products/taster-pack-pods",
    hasVariant: variants,
  };
  const buy =
    product.variants[c.linked && c.arm === "variant" ? "House Decaf" : "House"]
      .id;
  return [
    '<!doctype html><meta charset="utf-8">',
    '<link rel="buy" href="/buy/' + buy + ':1">',
    '<script type="application/ld+json">' +
      JSON.stringify(schema) +
      "</script>",
    "<main><h1>10 Pod Box</h1><p>10 home-compostable coffee pods in the blend of your choice</p>",
    ...names.map(
      (name) =>
        '<button blend-dot data-blend="' + name + '">' + name + "</button>",
    ),
    "<strong blend-step-note-name></strong></main>",
    "<script>",
    "const rule=" + JSON.stringify(c.rule) + ";",
    "const requested=location.search===" +
      JSON.stringify(selector) +
      '?"House Decaf":null;',
    'const saved=localStorage.getItem("blend");',
    "const priority={default:[],memory:[saved,requested],link:[requested,saved]};",
    'const choice=priority[rule].find(Boolean)||"House";',
    'for(const b of document.querySelectorAll("[blend-dot]")) b.classList.toggle("is-selected",b.dataset.blend===choice);',
    'document.querySelector("[blend-step-note-name]").textContent=choice;',
    "</script>",
  ].join("");
}

const browser = await chromium.launch({ headless: true });
async function capture(c, index) {
  const url = origin + "/ten-pack" + (c.arm === "variant" ? selector : "");
  const ctx = await browser.newContext({
    ...context,
    serviceWorkers: "block",
    acceptDownloads: false,
    storageState: {
      cookies: [],
      origins: c.saved
        ? [{ origin, localStorage: [{ name: "blend", value: c.saved }] }]
        : [],
    },
  });
  try {
    let count = 0;
    await ctx.routeWebSocket("**/*", (socket) => socket.close());
    await ctx.route("**/*", (route) => {
      if (++count !== 1 || route.request().url() !== url) return route.abort();
      return route.fulfill({
        contentType: "text/html; charset=utf-8",
        body: markup(c),
      });
    });
    const page = await ctx.newPage();
    const response = await page.goto(url, { timeout: 5000 });
    const first = await sample(page);
    await page.waitForTimeout(100);
    const second = await sample(page);
    if (count !== 1 || page.url() !== url || !response.ok())
      throw Error("Unexpected fixture request");
    return { index, html: await response.text(), samples: [first, second] };
  } finally {
    await ctx.close();
  }
}
try {
  const rows = [];
  for (let start = 0; start < cases.length; start += 4) {
    rows.push(
      ...(await Promise.all(
        cases.slice(start, start + 4).map((c, i) => capture(c, start + i)),
      )),
    );
  }
  process.stdout.write(JSON.stringify({ browser: browser.version(), rows }));
} finally {
  await browser.close();
}

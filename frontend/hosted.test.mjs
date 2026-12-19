// The Python test controls a local disposable PostgreSQL database and the app process.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { createInterface } from "node:readline";
const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const { base, codes } = JSON.parse((await lines.next()).value);
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/*", (route) => {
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
  const login = async (code) => {
    await page.getByLabel("Personal access code").fill(code);
    await click("Sign in");
    await page.locator(".lead h1").waitFor();
    await page.getByText(/Private workspace · Saved/).waitFor();
  };
  await page.goto(base);
  await login(codes[0]);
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
  await click("Sign out");
  await login(codes[1]);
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

// Local fixture only. No request goes to a merchant.
import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { once } from "node:events";
import { request } from "playwright-core";
import { run } from "./landing.mjs";

const grind = "https://grind.co.uk/products/taster-pack-pods";
const plan = {
  sessions: ["AB", "BA", "BA", "AB"],
  urls: { grind, variant: grind + "?variant=40922412449849" },
  context: {},
  samples_ms: [100, 250],
};

test("fresh sessions, retained state and access stop", async (t) => {
  let hits = 0;
  let limited = false;
  const server = createServer((req, res) => {
    hits++;
    if (limited) {
      res.writeHead(429);
      res.end();
      return;
    }
    const value = req.url === "/variant" ? "House Decaf" : "House";
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(
      '<main>10 Pod Box · 10 home-compostable coffee pods in the blend of your choice. House Decaf <strong blend-step-note-name hidden>House Decaf</strong><strong id="note" blend-step-note-name></strong><button id="dot" class="is-selected" blend-dot>Selected</button></main><script>localStorage.choice ||= "' +
        value +
        '";document.querySelector("#note").textContent=localStorage.choice;document.querySelector("#dot").dataset.blend=localStorage.choice;</script>',
    );
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const local = await request.newContext({
    baseURL: "http://127.0.0.1:" + server.address().port,
  });
  t.after(async () => {
    await local.dispose();
    server.close();
  });
  const fetchLocal = (route) =>
    local.get(route.request().url() === grind ? "/shared" : "/variant");
  const { rows } = await run(plan, fetchLocal);
  assert.equal(hits, 8);
  assert.deepEqual(
    rows.map((r) => r.samples[0].label),
    [
      "House",
      "House",
      "House Decaf",
      "House Decaf",
      "House Decaf",
      "House Decaf",
      "House",
      "House",
    ],
  );
  assert.ok(
    rows.every(
      (r) =>
        r.samples.length === 2 &&
        r.samples.every((s) => s.product && s.button === s.label),
    ),
  );
  limited = true;
  const blocked = await run(plan, fetchLocal);
  assert.equal(hits, 9);
  assert.equal(blocked.rows[0].status, 429);
  assert.ok(blocked.rows.slice(1).every((r) => r.failure === "stopped"));
  await assert.rejects(
    run(
      { ...plan, urls: { ...plan.urls, grind: "https://example.org" } },
      fetchLocal,
    ),
  );
});

import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { once } from "node:events";
import { request } from "playwright-core";
import { collect } from "./variant-probe.mjs";

test("fresh contexts, visible controls, no redirects or extra requests, access stop", async (t) => {
  const server = createServer((req, res) => {
    if (req.url === "/blocked") {
      res.writeHead(429);
      res.end();
      return;
    }
    const label =
      req.url === "/house"
        ? "House Decaf"
        : req.url === "/dark"
          ? "Dark Decaf"
          : "House";
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(`<main>10 Pod Box · 10 home-compostable coffee pods in the blend of your choice
  <strong blend-step-note-name hidden>Dark Decaf</strong>
  <strong blend-step-note-name id="label"></strong>
  <button blend-dot class="is-selected" id="button">Selected</button>
  <img src="/not-approved.jpg"></main>
  <script>localStorage.blend ||= "${label}";document.querySelector("#label").textContent=localStorage.blend;document.querySelector("#button").dataset.blend=localStorage.blend;fetch("/unapproved",{method:"POST"}).catch(()=>{});</script>`);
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
  let hits = 0;
  const fetchLocal = (route) => {
    hits++;
    const link = route.request().url();
    return local.get(
      hits > 3
        ? "/blocked"
        : link.includes("40922412449849")
          ? "/house"
          : link.includes("41179960999993")
            ? "/dark"
            : "/shared",
    );
  };
  const arms = ["house", "dark", "shared"];
  const data = await collect(arms, fetchLocal, [90, 180]);
  assert.equal(hits, 3);
  assert.deepEqual(
    data.rows.map((r) => r.samples[0].label),
    ["House Decaf", "Dark Decaf", "House"],
  );
  assert.ok(
    data.rows.every(
      (r) =>
        r.retained && r.samples.every((s) => s.button === s.label && s.product),
    ),
  );
  const restricted = await collect(arms, fetchLocal, [90, 180]);
  assert.equal(hits, 4);
  assert.deepEqual(
    restricted.rows.map((r) => r.failure),
    ["access", "stopped", "stopped"],
  );
  await assert.rejects(collect(["https://example.org", "shared"], fetchLocal));
});

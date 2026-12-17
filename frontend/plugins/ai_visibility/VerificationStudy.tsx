import { useState, useEffect } from "react";
type Step = {
  listings: string[];
  sources: string[];
  objective: string;
  total: number;
};
type Order = "live" | "catalogue" | "guided";
type Evidence = {
  name: string;
  url: string;
  shop: string;
  pence: number | null;
  eligible: boolean;
  selected: boolean;
  reason: string;
  source: {
    source: string;
    publisher: string;
    support: string;
    gtin?: string;
  } | null;
};
type Study = {
  date: string;
  calls: number;
  before: number;
  after: number;
  held: number;
  inspected: number;
  rows: Record<string, Evidence>;
  orders: Record<Order, Step[]>;
  sources: { shop: string; label: string; verified: number }[];
};
const labels = {
  live: "Live agent",
  catalogue: "Catalogue replay",
  guided: "Guided replay",
};
function offer(row: Evidence) {
  return (
    <a href={row.url} target="_blank" rel="noreferrer">
      {row.name}
    </a>
  );
}
export function VerificationStudy() {
  const [data, set] = useState<Study>(),
    [error, fail] = useState(false);
  const [order, select] = useState<Order>("live"),
    [round, change] = useState(0);
  useEffect(() => {
    fetch("/verification.json")
      .then((r) => r.json())
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!data)
    return (
      <p role="status">
        {error ? "Couldn’t open verification study." : "Loading evidence…"}
      </p>
    );
  const step = data.orders[order][round];
  const routes = Object.keys(labels) as Order[];
  const checks = Object.values(data.rows).filter((o) => o.source);
  const names = Object.fromEntries(data.sources.map((s) => [s.shop, s.label]));
  return (
    <section className="evaluation retailStudy">
      <div className="evalMeta">
        <span>GRIND / UK · FOLLOW-UP</span>
        <span>
          {data.date} · {data.calls} model requests
        </span>
      </div>
      <h1>Which products were worth checking first?</h1>
      <p>
        Eight of the eleven unread listings passed the UK ten-pack checks.
        Matching a manufacturer barcode resolved one more offer. The agent chose
        the same batches as catalogue order.
      </p>
      <div className="evalTotals">
        {[
          [data.before + " → " + data.after, "Verified offers"],
          [data.inspected + " / 23", "Listings checked"],
          [data.held, "Still held"],
          [
            checks.filter((r) => r.eligible).length + " / " + checks.length,
            "Compatibility gaps closed",
          ],
        ].map(([n, l]) => (
          <div key={l}>
            <b>{n}</b>
            <small>{l}</small>
          </div>
        ))}
      </div>
      <h3>Compare the order of checks</h3>
      <p className="sub">
        Each column counts newly supported offers so far. Both replays use the
        same saved pages. The guided rule was designed after the run.
      </p>
      <div className="tableScroll">
        <table>
          <thead>
            <tr>
              <th>Order</th>
              <th>6 checks</th>
              <th>12 checks</th>
              <th>16 checks</th>
            </tr>
          </thead>
          <tbody>
            {routes.map((k) => (
              <tr key={k}>
                <td>{labels[k]}</td>
                {data.orders[k].map((s, i) => (
                  <td key={i}>{s.total}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="filters" role="group" aria-label="Check order">
        {routes.map((k) => (
          <button key={k} aria-pressed={order === k} onClick={() => select(k)}>
            {labels[k]}
          </button>
        ))}
      </div>
      <div className="filters" role="group" aria-label="Batch">
        {data.orders[order].map((s, i) => (
          <button key={i} aria-pressed={round === i} onClick={() => change(i)}>
            Batch {i + 1}
          </button>
        ))}
      </div>
      <div role="status" className="stress">
        <strong>{step.total} new offers supported so far</strong>
        <p>{step.objective}</p>
      </div>
      <p className="sub">
        The objective describes the proposed trade-off. Secondary sources can
        only supply machine compatibility. The UK page supplies price, stock and
        environmental claims.
      </p>
      {[...step.listings, ...step.sources].map((id) => {
        const o = data.rows[id];
        return (
          <div className="retailRow" key={id}>
            <div>
              {offer(o)}
              <small>
                {o.source
                  ? "Compatibility · " + o.source.publisher
                  : "Product page · " + names[o.shop]}{" "}
                · {o.reason}
              </small>
            </div>
            <strong>
              {o.eligible && o.pence
                ? "£" + (o.pence / 100).toFixed(2)
                : "Held"}
            </strong>
          </div>
        );
      })}
      <h3>All five compatibility decisions</h3>
      {checks.map((o) => (
        <div className="retailRow" key={o.url}>
          <div>
            {offer(o)}
            <small>{o.reason}</small>
            <small>
              <a href={o.source!.source} target="_blank" rel="noreferrer">
                {o.source!.publisher} ↗
              </a>
              {o.source!.gtin ? " · GTIN " + o.source!.gtin : ""}
            </small>
          </div>
          <strong>{o.eligible ? "Resolved" : "Held"}</strong>
        </div>
      ))}
      <h3>What remains uncertain?</h3>
      <p>
        MaxiCoffee UK supplies{" "}
        {data.sources.find((s) => s.shop === "maxi")?.verified} of the{" "}
        {data.after} offers. Two new Waitrose listings need pack and machine
        evidence. Both Starbucks listings have conflicting prices. No additional
        home compostability claim was established.
      </p>
      <p className="sub">
        The agent used a fixed set of retailer listings and five researched
        source routes. This study covers the sample only. See Cross-retailer
        discovery for the original six offers.
      </p>
    </section>
  );
}

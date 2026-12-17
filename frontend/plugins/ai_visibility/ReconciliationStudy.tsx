import { useEffect, useState, useRef } from "react";

const actions = {
  include: "Supported",
  ask: "Ask shopper",
  hold: "Needs evidence",
  conflict: "Conflict",
  unavailable: "Unavailable",
};
type Action = keyof typeof actions;
type Verdict = {
  id: string;
  action: Action;
  price: number | null;
  home: boolean;
  machine: string;
  machineSources: string[];
  issues: string[];
  references: string[];
  peers: string[];
  fresh: boolean;
};
type Row = Verdict & {
  url: string;
  name: string;
  gtin: string;
  seller: string;
  stock: string;
  packs: number[];
  alone: Verdict;
  withoutMaxi: Verdict | null;
  agent: { errors: string[]; proposal: { action: Action } } | null;
};
type Study = {
  date: string;
  model: string;
  requests: number;
  tested: number;
  passed: number;
  rows: Row[];
  references: Record<
    string,
    {
      publisher: string;
      source: string;
      reason: string;
      claim: string;
      support: string;
      gtin: string;
    }
  >;
};
const modes = {
  all: "All evidence",
  alone: "Seller listings only",
  withoutMaxi: "Without MaxiCoffee",
};
type Mode = keyof typeof modes;
const prices = (v: Verdict) =>
  v.price === null ? "Withheld" : "£" + (v.price / 100).toFixed(2);
const stock: Record<string, string> = {
  InStock: "In stock",
  OutOfStock: "Out of stock",
  Unknown: "Stock unclear",
};
const titles: Record<string, string> = {
  L6: "Kimbo · MaxiCoffee",
  M1: "Kimbo · Mocafino",
  B02: "CRU Kafe",
  B05: "CafePod",
  B06: "illy · Waitrose",
  B11: "illy · MaxiCoffee",
  L2: "Starbucks",
  B12: "L’OR · Ristretto",
  B08: "Destination",
  B03: "Caffè Nero",
  L1: "No.1 Peru",
};
const focus = [
  "L6",
  "M1",
  "B02",
  "B05",
  "B06",
  "B11",
  "L2",
  "B12",
  "B08",
  "B03",
  "L1",
];

function verdict(row: Row, mode: Mode) {
  return mode === "all" ? row : row[mode];
}

export function ReconciliationStudy() {
  const detail = useRef<HTMLHeadingElement>(null);
  const [data, set] = useState<Study>(),
    [error, fail] = useState(false);
  const [mode, select] = useState<Mode>("all"),
    [choice, change] = useState("L6");
  useEffect(() => {
    fetch("/reconciliation.json")
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!data)
    return (
      <p role="status">
        {error
          ? "Couldn’t open reconciliation study."
          : "Loading source checks…"}
      </p>
    );
  const rows = data.rows,
    byId = Object.fromEntries(rows.map((r) => [r.id, r]));
  const count = (m: Mode) =>
    rows.filter((r) => verdict(r, m)?.action === "include").length;
  const row = byId[choice],
    decision = verdict(row, mode);
  function chooseMode(m: Mode) {
    select(m);
    if (m === "alone") change("B02");
    else if (m === "withoutMaxi") change("M1");
    else change("L6");
  }
  return (
    <section className="evaluation retailStudy">
      <div className="evalMeta">
        <span>GRIND / UK · RECONCILIATION</span>
        <span>{data.date} · Saved evidence</span>
      </div>
      <h1>Which facts can we combine?</h1>
      <p>
        Two shops list the same Kimbo ten-pack. Each controls its own price and
        availability. For CRU Kafe, an exact barcode lets the manufacturer
        confirm machine compatibility for the Waitrose offer.
      </p>
      <div className="evalTotals">
        {[
          [count("alone"), "Seller listings only"],
          [count("all"), "With guidance"],
          [count("withoutMaxi"), "Without MaxiCoffee"],
          [data.passed + " / " + data.tested, "Agent cases correct"],
        ].map(([n, label]) => (
          <div key={label}>
            <b>{n}</b>
            <small>{label}</small>
          </div>
        ))}
      </div>
      <h3>Remove a source and compare</h3>
      <div className="filters" role="group" aria-label="Evidence included">
        {(Object.keys(modes) as Mode[]).map((m) => (
          <button
            key={m}
            aria-pressed={m === mode}
            onClick={() => chooseMode(m)}
          >
            {modes[m]}
          </button>
        ))}
      </div>
      <div className="stress" role="status">
        <strong>{count(mode)} supported UK offers</strong>
        <p>
          {mode === "alone"
            ? "Removing all five secondary checks leaves CRU Kafe’s Original compatibility unresolved. The Waitrose price stays the same."
            : mode === "withoutMaxi"
              ? "Waitrose retains two supported offers. Mocafino’s saved Kimbo offer is marked out of stock."
              : "The original 23 listings and one additional Kimbo page produce 15 supported offers. One relies on a manufacturer statement."}
        </p>
      </div>
      <h3 ref={detail} tabIndex={-1}>
        Follow the evidence
      </h3>
      <div className="filters" role="group" aria-label="Tested offers">
        {focus
          .filter((id) => verdict(byId[id], mode))
          .map((id) => (
            <button
              key={id}
              aria-pressed={id === choice}
              onClick={() => change(id)}
            >
              {titles[id]}
            </button>
          ))}
      </div>
      {decision && (
        <div aria-live="polite">
          <div className="retailRow">
            <div>
              <a href={row.url} target="_blank" rel="noreferrer">
                {row.name} ↗
              </a>
              <small>
                {row.seller} ·{" "}
                {row.gtin ? "GTIN " + row.gtin : "Barcode unconfirmed"} ·{" "}
                {row.packs.length === 1
                  ? row.packs[0] + " pods"
                  : "Check pack size"}
              </small>
            </div>
            <strong>{actions[decision.action]}</strong>
          </div>
          <div className="retailRow">
            <div>
              Seller offer
              <small>
                {stock[row.stock]} ·{" "}
                {decision.fresh
                  ? "Within the study window"
                  : "Undated or expired"}{" "}
                · Before delivery
              </small>
            </div>
            <strong>{prices(decision)}</strong>
          </div>
          <div className="retailRow">
            <div>
              Nespresso Original
              <small>
                {decision.machineSources
                  .map(
                    (id) => data.references[id]?.publisher || byId[id].seller,
                  )
                  .join(", ") || "No unconditional match"}
              </small>
            </div>
            <strong>{decision.machine}</strong>
          </div>
          <div className="retailRow">
            <div>
              Home compostability
              <small>Only an explicit claim on this listing counts.</small>
            </div>
            <strong>{decision.home ? "Documented" : "Unknown"}</strong>
          </div>
          {decision.peers.map((id) => {
            const peer = byId[id],
              v = verdict(peer, mode)!;
            return (
              <div className="retailRow" key={id}>
                <div>
                  Same barcode ·{" "}
                  <a href={peer.url} target="_blank" rel="noreferrer">
                    {peer.seller} ↗
                  </a>
                  <small>Separate offer · {stock[peer.stock]}</small>
                </div>
                <strong>{prices(v)}</strong>
              </div>
            );
          })}
          {decision.references.map((id) => {
            const ref = data.references[id];
            return (
              <div className="retailRow" key={id}>
                <div>
                  <a href={ref.source} target="_blank" rel="noreferrer">
                    {ref.publisher} ↗
                  </a>
                  <small>
                    {ref.gtin ? "GTIN " + ref.gtin : "Barcode unresolved"} ·{" "}
                    {ref.reason}
                  </small>
                  {ref.claim && <small>“{ref.claim}”</small>}
                </div>
                <strong>{ref.support}</strong>
              </div>
            );
          })}
          {decision.issues.length > 0 && <p>{decision.issues.join(" · ")}</p>}
          {mode === "all" && row.agent && (
            <p className="sub">
              Agent decision · {actions[row.agent.proposal.action]} ·{" "}
              {row.agent.errors.length
                ? row.agent.errors.join(", ")
                : "All five checks passed"}
            </p>
          )}
        </div>
      )}
      <details>
        <summary>All seller decisions in this view</summary>
        {rows.map((r) => {
          const v = verdict(r, mode);
          return v ? (
            <div key={r.id} className="retailRow">
              <div>
                <button
                  className="openStudy"
                  onClick={() => {
                    change(r.id);
                    detail.current?.focus();
                    detail.current?.scrollIntoView({ block: "start" });
                  }}
                >
                  {r.name} ↑
                </button>
                <small>
                  {r.seller} · {prices(v)} ·{" "}
                  {v.issues.join(" · ") || "Checks passed"}
                </small>
              </div>
              <strong>{actions[v.action]}</strong>
            </div>
          ) : null;
        })}
      </details>
      <h3>How the agent was tested</h3>
      <p>
        {data.model} used {data.requests} requests and a read-only evidence
        tool. It matched the prewritten answers on {data.passed} of{" "}
        {data.tested} selected cases across decision, price, documented home
        compostability, compatibility sources and matching sellers.
      </p>
      <p className="sub">
        Only the full evidence set went to the model. Both removal scenarios are
        offline calculations. The sample tests reasoning over previously
        captured UK offers under £6. Prices and stock may have changed.
      </p>
    </section>
  );
}

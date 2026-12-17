import { useState, useEffect } from "react";

type Route = "continue" | "page" | "refine";
type Snapshot = {
  product: string;
  selected: Route;
  reference: string;
  eligible: number;
  observed: boolean;
  steps: {
    action: string;
    reason: string;
    added: number;
    overlap: number;
    gains: number;
  }[];
  comparison: {
    action: Route;
    hits: number;
    distinct: number;
    misses: string[];
  }[];
};
type Results = {
  live: Snapshot;
  replay: Snapshot;
  rows: {
    name: string;
    url: string;
    pence: number;
    step: number;
    accepted: boolean;
  }[];
  admitted: { hits: number; precision: number; recall: number };
  model: string;
  date: string;
  calls: number;
  inspected: number;
  seconds: number;
  usage: { input: number; cached: number; output: number };
};
const choices = {
  continue: "Cards 19–36",
  page: "Next page",
  refine: "Add pack size",
};
const pct = (v: number) =>
  new Intl.NumberFormat("en-GB", {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(v);

function Comparison({ study }: { study: Snapshot }) {
  const [action, select] = useState<Route>(study.selected);
  const row = study.comparison.find((r) => r.action === action)!;
  const third = study.steps[2];
  const chosen = action === study.selected;
  const name = study.product === "salt" ? "salt" : "crisps";
  return (
    <>
      <h3>How the selector chose the third step</h3>
      <div className="tableScroll">
        <table>
          <thead>
            <tr>
              <th>Selector decision</th>
              <th>New listings</th>
              <th>Repeats</th>
              <th>New matches</th>
            </tr>
          </thead>
          <tbody>
            {study.steps.map((s, i) => (
              <tr key={s.action}>
                <td>
                  {i + 1}.{" "}
                  {
                    [study.product, "Browse category", choices[study.selected]][
                      i
                    ]
                  }
                </td>
                <td>{s.added}</td>
                <td>{s.overlap}</td>
                <td>{s.gains}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        {third.reason}.{" "}
        {study.observed
          ? "The first 18 shelf cards added no new candidates. Adding 125g to the search found both missing salts."
          : "The first shelf batch yielded three new candidates. Continuing on the same page reached Mushroom at position 27."}
      </p>
      <p className="sub">
        The selector sees overlap and candidates that pass the price and pack
        screen. New matches are calculated afterwards using the{" "}
        <a href={study.reference} target="_blank" rel="noreferrer">
          independent shelf review
        </a>
        .
      </p>
      <h3>Try a different third step</h3>
      <p className="sub">
        Keep the first two batches fixed. Compare 54 card slots across three
        steps using recorded data. No live calls.
      </p>
      <div className="filters" role="group" aria-label="Third step">
        {study.comparison.map((r) => (
          <button
            aria-pressed={action === r.action}
            key={r.action}
            onClick={() => select(r.action)}
          >
            {r.action === "refine" ? name + " 125g" : choices[r.action]}
            {r.action === study.selected ? " · Selected" : ""}
          </button>
        ))}
      </div>
      <div role="status" aria-live="polite">
        <div className="evalTotals">
          {[
            [row.hits + " / " + study.eligible, "Eligible offers found"],
            [row.distinct, "Distinct listings"],
            [54 - row.distinct, "Repeat cards"],
            [pct(row.hits / study.eligible), "Retrieval recall"],
          ].map(([v, l]) => (
            <div key={l}>
              <b>{v}</b>
              <small>{l}</small>
            </div>
          ))}
        </div>
        <p>
          <b>
            {chosen && study.observed ? "Live retrieval" : "Offline replay"}
          </b>{" "}
          ·{" "}
          {row.misses.length
            ? "Missed " + row.misses.join(", ") + "."
            : "All reference offers surfaced."}
        </p>
      </div>
      <p className="sub">
        Replays use stored result lists. The saved shelf and live category
        shared the first 18 IDs. Only the live salt run tested the selector and
        model together.
      </p>
    </>
  );
}

export function RetrievalStudy() {
  const [data, setData] = useState<Results>();
  const [error, setError] = useState(false);
  const [live, setLive] = useState(true);
  useEffect(() => {
    fetch("/retrieval-strategy.json")
      .then((r) => r.json())
      .then(setData)
      .catch(() => setError(true));
  }, []);
  if (!data)
    return (
      <p role="status">
        {error ? "Couldn’t open the study." : "Loading decisions…"}
      </p>
    );
  return (
    <section className="evaluation">
      <div className="evalMeta">
        <span>SOUS CHEF UK / RETRIEVAL STRATEGY</span>
        <span>
          {data.date} · {data.model}
        </span>
      </div>
      <h1>Which route finds more eligible offers?</h1>
      <div className="filters" role="group" aria-label="Strategy studies">
        <button aria-pressed={live} onClick={() => setLive(true)}>
          Salt · Live test
        </button>
        <button aria-pressed={!live} onClick={() => setLive(false)}>
          Crisps · Replay
        </button>
      </div>
      {live ? (
        <>
          <p>
            The agent verified{" "}
            <strong>
              {data.admitted.hits} of {data.live.eligible}
            </strong>{" "}
            eligible salts for a fictional launch. Each offer had to be in
            stock, in a single 125g pack and priced at £6 or less.
          </p>
          <div className="evalTotals">
            {[
              [pct(data.admitted.precision), "Verified precision"],
              [pct(data.admitted.recall), "Reference recall"],
              [data.inspected, "Listings inspected"],
              [data.calls, "Model requests"],
            ].map(([v, l]) => (
              <div key={l}>
                <b>{v}</b>
                <small>{l}</small>
              </div>
            ))}
          </div>
          <p className="sub">
            The agent had no answer key. Results cover the 57 listings reviewed
            on this retailer. One run cannot establish a winning strategy across
            markets.
          </p>
        </>
      ) : (
        <p>
          The earlier agent jumped to page two and missed Bret’s Mushroom. The
          new selector found all six eligible offers in a replay of the known
          125g crisps brief. This tests retrieval only.
        </p>
      )}
      <Comparison key={String(live)} study={live ? data.live : data.replay} />
      {live && (
        <>
          <h3>Verified in the live run</h3>
          <div className="tableScroll">
            <table>
              <thead>
                <tr>
                  <th>Offer</th>
                  <th>Price</th>
                  <th>First seen</th>
                </tr>
              </thead>
              <tbody>
                {data.rows
                  .filter((r) => r.accepted)
                  .map((r) => (
                    <tr key={r.url}>
                      <td>
                        <a href={r.url} target="_blank" rel="noreferrer">
                          {r.name}
                        </a>
                      </td>
                      <td>£{(r.pence / 100).toFixed(2)}</td>
                      <td>Step {r.step}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <p className="sub">
            {data.seconds}s · {data.usage.input.toLocaleString("en-GB")} input
            tokens ({data.usage.cached.toLocaleString("en-GB")} cached) ·{" "}
            {data.usage.output} output tokens
          </p>
          <details className="trial">
            <summary>What needed fixing after the test?</summary>
            <p>
              The screening rules sent three 1kg packs to inspection and would
              have accepted salted almonds. The agent excluded all four. Offline
              checks now recognise kilogram labels and require salt as the main
              product. The live score remains unchanged.
            </p>
          </details>
        </>
      )}
    </section>
  );
}

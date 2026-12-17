import { useState } from "react";

type Outcome = {
  requests: number;
  reads: number;
  cards: number;
  distinct: number;
  inspected: number;
  accepted: number;
  recall: number;
  precision: number;
  seconds: number;
  tokens: { input: number; output: number; cached: number };
};
export type Comparison = {
  previous: Outcome;
  current: Outcome;
  eligible: number;
  remaining: number;
  coverage: {
    screened_in: number;
    checked: number;
    inspection_fraction: number;
    unresolved: string[];
    withheld: number;
  };
  rows: {
    name: string;
    url: string;
    before: boolean;
    after: boolean;
    seen: boolean;
  }[];
  steps: {
    source: string;
    page: number;
    added: number;
    overlap: number;
    candidates: number;
    matches: number;
    withheld: number;
  }[];
  swaps: { term: string; hits: number }[];
};
const pct = (v: number) =>
  new Intl.NumberFormat("en-GB", {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(v);

export function AdaptiveStudy({
  study,
  reference,
}: {
  study: Comparison;
  reference: string;
}) {
  const [changed, setChanged] = useState(true);
  const { current, previous, coverage, eligible } = study;
  const compared = study.rows.filter((r) => !changed || r.before !== r.after);
  return (
    <>
      <h1>Did adaptive search find the missing crisps?</h1>
      <p>
        Yes. The agent found Bret’s Garlic &amp; Parsley Butter through a
        category link. It missed Mushroom this time. Both runs verified{" "}
        {current.accepted} of {eligible} eligible offers.
      </p>
      <p className="sub">
        Same brief for Moorfield Kitchen · In-stock potato crisps · Single 125g
        bag · Up to £4.90. Both runs used three discovery reads, 54 card slots
        and five model requests.
      </p>
      <div className="evalTotals">
        {[
          [current.distinct, "Distinct listings"],
          [current.inspected, "Product reads"],
          [pct(current.precision), "Precision"],
          [pct(current.recall), "Reference recall"],
        ].map(([value, label]) => (
          <div key={label}>
            <b>{value}</b>
            <small>{label}</small>
          </div>
        ))}
      </div>
      <h3>Which offers changed?</h3>
      <div className="filters" role="group" aria-label="Offer comparison">
        <button aria-pressed={changed} onClick={() => setChanged(true)}>
          Changes only
        </button>
        <button aria-pressed={!changed} onClick={() => setChanged(false)}>
          All eligible offers
        </button>
      </div>
      <div className="tableScroll">
        <table>
          <thead>
            <tr>
              <th>Reference listing</th>
              <th>Keyword search</th>
              <th>Adaptive</th>
            </tr>
          </thead>
          <tbody>
            {compared.map((r) => (
              <tr key={r.url}>
                <td>
                  <a href={r.url} target="_blank" rel="noreferrer">
                    {r.name}
                  </a>
                </td>
                <td>{r.before ? "Verified" : "Missed"}</td>
                <td>
                  <strong>
                    {r.after ? "Verified" : r.seen ? "Held" : "Unseen"}
                  </strong>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>How the agent spent three reads</h3>
      <div className="tableScroll">
        <table>
          <thead>
            <tr>
              <th>Discovery page</th>
              <th>New</th>
              <th>Repeated</th>
              <th>New candidates</th>
              <th>New matches</th>
            </tr>
          </thead>
          <tbody>
            {study.steps.map((s, i) => (
              <tr key={i}>
                <td>
                  {i + 1}. {s.source} · p{s.page}
                </td>
                <td>{s.added}</td>
                <td>{s.overlap}</td>
                <td>{s.candidates}</td>
                <td>{s.matches}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="sub">
        Candidates passed the initial price and size screen. New matches use the{" "}
        <a href={reference} target="_blank" rel="noreferrer">
          reviewed shelf
        </a>{" "}
        after the run. The agent had no reference count or product names in its
        brief.
      </p>
      <h3>How much did it check?</h3>
      <p>
        The agent inspected {coverage.checked} of {coverage.screened_in}{" "}
        candidates ({pct(coverage.inspection_fraction)}). Five qualified and
        three were out of stock. It skipped a corn tortilla listing. Total
        retailer coverage remains unknown.
      </p>
      <p>
        The 18-card limit hid {coverage.withheld} category cards across two
        pages. Mushroom was 27th in the recorded category order. The agent moved
        to page two after the first 18 cards.
      </p>
      <details className="trial">
        <summary>Compare effort and replay the third read</summary>
        <div className="tableScroll">
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th>Keyword</th>
                <th>Adaptive</th>
              </tr>
            </thead>
            <tbody>
              {(
                [
                  ["Discovery reads", previous.reads, current.reads],
                  ["Cards", previous.cards, current.cards],
                  ["Distinct listings", previous.distinct, current.distinct],
                  ["Product reads", previous.inspected, current.inspected],
                  ["Model requests", previous.requests, current.requests],
                  ["Input tokens", previous.tokens.input, current.tokens.input],
                  [
                    "Cached input",
                    previous.tokens.cached,
                    current.tokens.cached,
                  ],
                  [
                    "Output tokens",
                    previous.tokens.output,
                    current.tokens.output,
                  ],
                  ["Seconds", previous.seconds, current.seconds],
                ] as const
              ).map(([label, a, b]) => (
                <tr key={label}>
                  <td>{label}</td>
                  <td>{a}</td>
                  <td>{b}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h4>Offline replay</h4>
        <p>
          Keep the first two adaptive reads and substitute a previously recorded
          keyword page for the third. These counts measure retrieval only. The
          agent did not run again.
        </p>
        <ul>
          {study.swaps.map((s) => (
            <li key={s.term}>
              “{s.term}” surfaced {s.hits} of {eligible} across the three pages.
            </li>
          ))}
        </ul>
        <p className="sub">
          This follow-up uses a known benchmark. A fresh brief is needed to test
          whether this strategy transfers.
        </p>
      </details>
    </>
  );
}

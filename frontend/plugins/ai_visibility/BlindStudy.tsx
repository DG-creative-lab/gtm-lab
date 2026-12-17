import { useEffect, useState } from "react";

type Run = {
  calls: number;
  seconds: number;
  inspected: number;
  selected: number;
  tokens: { input: number; cached: number; output: number };
  queries: { term: string; count: number; error: string | null }[];
};
const labels = {
  found: "In search results",
  inspected: "Inspected",
  proposed: "Agent proposed",
  admitted: "Passed checks",
};
type Stage = keyof typeof labels;
type Study = {
  model: string;
  reviewed: string;
  eligible: number;
  reference: string;
  live: Run;
  diagnostic: Run;
  totals: Record<Stage, number>;
  rows: ({
    id: string;
    name: string;
    url: string;
    exclude: string;
    category_pence: number;
  } & Record<Stage, boolean>)[];
};

export function BlindStudy() {
  const [study, setStudy] = useState<Study>(),
    [error, setError] = useState(false);
  const [saved, setSaved] = useState(false),
    [all, setAll] = useState(false);
  useEffect(() => {
    fetch("/terra-blind.json")
      .then((r) => r.json())
      .then(setStudy)
      .catch(() => setError(true));
  }, []);
  if (!study)
    return (
      <p role="status">
        {error ? "Couldn’t open this study." : "Opening discovery results…"}
      </p>
    );
  const run = saved ? study.diagnostic : study.live;
  const rows = study.rows.filter((r) => all || !r.exclude);
  return (
    <section className="evaluation">
      <div className="evalMeta">
        <span>WAITROSE UK / BLIND DISCOVERY</span>
        <span>
          {study.reviewed} · {study.model}
        </span>
      </div>
      <h1>Which products compete with Fieldstone Pantry?</h1>
      <p>
        Find plain dried durum spaghetti for a fictional launch. Include organic
        and own labels in a single 500g pack at £2.25 or less. Check each offer
        against its product page.
      </p>
      <p className="sub">
        A separate review of the{" "}
        <a href={study.reference} target="_blank" rel="noreferrer">
          Waitrose shelf
        </a>{" "}
        found {study.eligible} eligible listings among {study.rows.length}. The
        agent received the brief without the names or count.
      </p>
      <div className="filters" role="group" aria-label="Collection method">
        <button aria-pressed={!saved} onClick={() => setSaved(false)}>
          Live search · Incomplete
        </button>
        <button aria-pressed={saved} onClick={() => setSaved(true)}>
          Saved search · Diagnostic
        </button>
      </div>
      {saved ? (
        <>
          <h3>Four correct choices. One held for review.</h3>
          <p>
            The agent searched a saved page of 40 results and opened{" "}
            {run.inspected} live listings. Each count below tracks the four
            eligible products.
          </p>
          <div className="evalTotals">
            {(Object.keys(labels) as Stage[]).map((key) => (
              <div key={key}>
                <b>
                  {study.totals[key]} / {study.eligible}
                </b>
                <small>{labels[key]}</small>
              </div>
            ))}
          </div>
          <p>
            All three accepted offers matched the reference. The drying check
            held De Cecco because its storage advice mentions avoiding dampness
            without using the word “dry”. That brought recall down to 75%.
          </p>
          <p className="sub">
            This measures selection and verification on one saved page. Live
            search remains unproven.
          </p>
        </>
      ) : (
        <>
          <h3>All three searches failed</h3>
          <p>
            The agent declined to recommend products without a listing to
            inspect. Precision and recall are unavailable. The original run did
            not record the cause of the failures.
          </p>
          <button className="openStudy" onClick={() => setSaved(true)}>
            See what happened with the saved search →
          </button>
        </>
      )}
      <h3>Search attempts</h3>
      <div className="tableScroll">
        <table>
          <thead>
            <tr>
              <th>Agent query</th>
              <th>Outcome</th>
            </tr>
          </thead>
          <tbody>
            {run.queries.map((q) => (
              <tr key={q.term}>
                <td>{q.term}</td>
                <td>{q.error || q.count + " saved results"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="sub">
        {run.calls} model requests · {run.inspected} listing reads ·{" "}
        {run.selected} proposals · {run.seconds}s<br />
        {run.tokens.input.toLocaleString("en-GB")} input tokens (
        {run.tokens.cached.toLocaleString("en-GB")} cached) ·{" "}
        {run.tokens.output} output tokens
      </p>
      {saved && (
        <>
          <h3>Reference comparison</h3>
          <label>
            <input
              type="checkbox"
              checked={all}
              onChange={(e) => setAll(e.target.checked)}
            />{" "}
            Include excluded products
          </label>
          <div className="tableScroll">
            <table>
              <thead>
                <tr>
                  <th>Listing</th>
                  <th>Shelf price</th>
                  <th>Reference</th>
                  <th>Agent</th>
                  <th>Checks</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <a href={r.url} target="_blank" rel="noreferrer">
                        {r.name}
                      </a>
                    </td>
                    <td>£{(r.category_pence / 100).toFixed(2)}</td>
                    <td>{r.exclude || "Eligible"}</td>
                    <td>
                      {r.proposed
                        ? "Proposed"
                        : r.inspected
                          ? "Inspected"
                          : r.found
                            ? "Seen"
                            : "Unseen"}
                    </td>
                    <td>
                      {r.admitted ? "Accepted" : r.proposed ? "Held" : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="sub">
            Prices reflect the category at review. Listing pages can change.
            Availability was checked without a postcode or checkout.
          </p>
        </>
      )}
    </section>
  );
}

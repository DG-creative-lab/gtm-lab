import { AdaptiveStudy, type Comparison } from "./AdaptiveStudy";
import { useEffect, useState } from "react";

type Run = {
  calls: number;
  seconds: number;
  inspected: number;
  selected: number;
  tokens: { input: number; cached: number; output: number };
  queries: {
    term: string;
    count: number;
    error: string | null;
    added?: number;
    eligible?: number;
  }[];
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

  totals: Record<Stage, number>;
  rows: ({
    id: string;
    name: string;
    url: string;
    exclude: string;
    category_pence: number;
  } & Record<Stage, boolean>)[];
};

type Archive = Study & {
  adaptive: Comparison;
  diagnostic: Run;
  checks: number[];
  replay: number;
  second: Study & { precision: number; recall: number; distinct: number };
};
const percent = (value: number) =>
  (100 * value).toFixed(1).replace(/\.0$/, "") + "%";

export function BlindStudy() {
  const [archive, setStudy] = useState<Archive>(),
    [error, setError] = useState(false);
  const [view, setView] = useState("adaptive"),
    [all, setAll] = useState(false);
  useEffect(() => {
    fetch("/terra-blind.json")
      .then((r) => r.json())
      .then(setStudy)
      .catch(() => setError(true));
  }, []);
  if (!archive)
    return (
      <p role="status">
        {error ? "Couldn’t open this study." : "Opening discovery results…"}
      </p>
    );
  const crisps = view === "crisps" || view === "adaptive",
    saved = view === "saved";
  const study = crisps ? archive.second : archive;
  const run = saved ? archive.diagnostic : study.live;
  const rows = study.rows.filter((r) => all || !r.exclude);
  const header = (
    <>
      <div className="filters" role="group" aria-label="Discovery studies">
        {[
          ["adaptive", "Sous Chef · Adaptive"],
          ["crisps", "Sous Chef · Keywords"],
          ["saved", "Waitrose · Diagnostic"],
          ["original", "Waitrose · First attempt"],
        ].map(([key, label]) => (
          <button
            key={key}
            aria-pressed={view === key}
            onClick={() => {
              setView(key);
              setAll(false);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="evalMeta">
        <span>
          {crisps ? "SOUS CHEF UK" : "WAITROSE UK"} /{" "}
          {view === "adaptive" ? "SAME-BRIEF RETEST" : "BLIND DISCOVERY"}
        </span>
        <span>
          {study.reviewed} · {study.model}
        </span>
      </div>
    </>
  );
  if (view === "adaptive")
    return (
      <section className="evaluation">
        {header}
        <AdaptiveStudy study={archive.adaptive} reference={study.reference} />
      </section>
    );
  return (
    <section className="evaluation">
      {header}
      <h1>
        Which products compete with{" "}
        {crisps ? "Moorfield Kitchen" : "Fieldstone Pantry"}?
      </h1>
      {crisps ? (
        <p>
          Find in-stock potato crisps in a single 125g bag at £4.90 or less for
          a fictional launch. Include all flavours and verify the exact pack
          before recommending it.
        </p>
      ) : (
        <p>
          Find plain dried durum spaghetti for a fictional launch. Include
          organic and own labels in a single 500g pack at £2.25 or less. Check
          each offer against its product page.
        </p>
      )}
      <p className="sub">
        A separate review of the{" "}
        <a href={study.reference} target="_blank" rel="noreferrer">
          {crisps ? "Sous Chef shelf" : "Waitrose shelf"}
        </a>{" "}
        found {study.eligible} eligible listings among {study.rows.length}. The
        agent received the brief without the names or count.
      </p>
      {!crisps && (
        <p className="sub">
          After the fix, the three live connector checks returned{" "}
          {archive.checks.join(", ")} results respectively. Rechecking the
          original proposals with the new rule accepted {archive.replay} of{" "}
          {archive.eligible}, including De Cecco. These checks used no
          additional model calls. The original results follow.
        </p>
      )}
      {saved || crisps ? (
        <>
          {crisps ? (
            <>
              <h3>
                {percent(archive.second.precision)} precision ·{" "}
                {percent(archive.second.recall)} recall
              </h3>
              <p>
                Three searches surfaced {archive.second.distinct} distinct
                listings. The agent checked {run.inspected} live pages and
                selected the correct 125g variant of Torres Black Truffle. The
                counts below track the six eligible products.
              </p>
            </>
          ) : (
            <>
              <h3>Four correct choices. One held for review.</h3>
              <p>
                The agent searched a saved page of 40 results and opened{" "}
                {run.inspected} live listings. Each count below tracks the four
                eligible products.
              </p>
            </>
          )}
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
          {crisps ? (
            <p>
              <strong>Where coverage fell short</strong> ·{" "}
              {rows
                .filter((r) => !r.exclude && !r.found)
                .map((r) => (
                  <a key={r.id} href={r.url} target="_blank" rel="noreferrer">
                    {r.name}
                  </a>
                ))}{" "}
              was absent from all three first pages. Every eligible offer
              returned by search passed verification.
            </p>
          ) : (
            <>
              <p>
                All three accepted offers matched the reference. The drying
                check held De Cecco because its storage advice mentions avoiding
                dampness without using the word “dry”. That brought recall down
                to 75%.
              </p>
              <p className="sub">
                This diagnostic measures selection and verification on one saved
                page.
              </p>
            </>
          )}
        </>
      ) : (
        <>
          <h3>All three searches failed</h3>
          <p>
            The agent declined to recommend products without a listing to
            inspect. Precision and recall are unavailable. The original run did
            not record the cause of the failures.
          </p>
          <button className="openStudy" onClick={() => setView("saved")}>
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
              {crisps && (
                <>
                  <th>New listings</th>
                  <th>New matches</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {run.queries.map((q) => (
              <tr key={q.term}>
                <td>{q.term}</td>
                <td>
                  {q.error ||
                    q.count + (crisps ? " live results" : " saved results")}
                </td>
                {crisps && (
                  <>
                    <td>{q.added}</td>
                    <td>{q.eligible}</td>
                  </>
                )}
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
      {(saved || crisps) && (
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
